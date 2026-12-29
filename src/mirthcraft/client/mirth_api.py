"""Async Mirth Connect / Open Integration Engine REST client."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime
from typing import Any

import httpx
from cryptography import x509
from lxml import etree

from mirthcraft.client.endpoints import (
    ApiPaths,
    channel_control_path,
    channel_deploy_path,
    channel_path,
    channel_statistics_path,
    channel_undeploy_path,
    code_template_library_path,
    code_template_path,
    message_path,
    messages_count_path,
    messages_path,
)
from mirthcraft.config import AppDefaults, EnvironmentProfile, PolicyProfile
from mirthcraft.core.xml_safe import fromstring_safe, local_name

logger = logging.getLogger(__name__)

# OIE DashboardStatus XStream alias
STATUS_LIST_KEYS = ("dashboardStatus", "channelStatus")


class MirthApiError(Exception):
    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        body: str | None = None,
        method: str | None = None,
        path: str | None = None,
    ):
        super().__init__(message)
        self.status_code = status_code
        self.body = body
        self.method = method
        self.path = path

    def format_summary(self) -> str:
        """Return concise method/path/status text safe for MCP and UI diagnostics."""
        if self.method and self.path and self.status_code is not None:
            return f"{self.method} {self.path} failed (HTTP {self.status_code})"
        if self.status_code is not None:
            return f"{self} (HTTP {self.status_code})"
        return str(self)


class MirthClient:
    """Cookie-session client with CSRF header and optional TLS verification."""

    def __init__(
        self,
        profile: EnvironmentProfile,
        defaults: AppDefaults | None = None,
        *,
        password: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.profile = profile
        self.defaults = defaults or AppDefaults()
        self._password = password if password is not None else profile.resolve_password()
        if profile.policy == PolicyProfile.PROD and profile.verify_ssl is False:
            raise MirthApiError("PROD profile requires verify_ssl=true")
        verify: bool | str = profile.ca_bundle_path or profile.verify_ssl
        self._client = httpx.AsyncClient(
            base_url=profile.base_url.rstrip("/"),
            verify=verify,
            timeout=self.defaults.request_timeout_seconds,
            transport=transport,
            headers={
                self.defaults.csrf_header_name: self.defaults.csrf_header_value,
                "Accept": "application/json, application/xml, text/xml, */*",
            },
        )
        self._logged_in = False
        self._login_lock = asyncio.Lock()
        self._session_generation = 0

    async def aclose(self) -> None:
        if self._logged_in:
            try:
                await self.logout()
            except Exception:  # noqa: BLE001 - best-effort logout on close
                logger.debug("Logout during aclose failed", exc_info=True)
        await self._client.aclose()

    async def __aenter__(self) -> MirthClient:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.aclose()

    async def _login_unlocked(self) -> None:
        """Perform login while caller already holds `_login_lock`."""
        if self._logged_in:
            return
        if not self._password:
            raise MirthApiError(
                f"Password not set. Export {self.profile.password_env} "
                f"(or {self.profile.password_file_env})."
            )
        response = await self._client.post(
            ApiPaths.LOGIN,
            data={"username": self.profile.username, "password": self._password},
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        if response.status_code >= 400:
            raise MirthApiError(
                f"POST {ApiPaths.LOGIN} failed",
                status_code=response.status_code,
                body=response.text[:500],
                method="POST",
                path=ApiPaths.LOGIN,
            )
        self._logged_in = True
        self._session_generation += 1

    async def login(self) -> None:
        async with self._login_lock:
            await self._login_unlocked()

    async def logout(self) -> None:
        async with self._login_lock:
            try:
                if self._logged_in:
                    await self._client.post(ApiPaths.LOGOUT)
            finally:
                self._logged_in = False

    async def _ensure_session(self) -> None:
        if not self._logged_in:
            await self.login()

    @staticmethod
    def _should_relogin(response: httpx.Response) -> bool:
        if response.status_code == 401:
            return True
        if response.status_code != 403:
            return False
        body = (response.text or "").lower()
        # RBAC permission denials should NOT trigger re-login.
        if "missing permission" in body or "not authorized" in body:
            return False
        # CSRF / session style failures may say forbidden without RBAC wording.
        return "csrf" in body or "session" in body or "login" in body or body.strip() == ""

    async def request(
        self,
        method: str,
        path: str,
        *,
        accept: str | None = None,
        params: Any = None,
        content: bytes | str | None = None,
        headers: dict[str, str] | None = None,
        retry_on_auth: bool = True,
    ) -> httpx.Response:
        await self._ensure_session()
        req_headers = dict(headers or {})
        if accept:
            req_headers["Accept"] = accept
        session_gen = self._session_generation
        response = await self._client.request(
            method,
            path,
            params=params,
            content=content,
            headers=req_headers,
        )
        if retry_on_auth and self._should_relogin(response):
            logger.info("Session expired; re-login and retry once")
            async with self._login_lock:
                # Only the first waiter for this generation performs re-login.
                if self._session_generation == session_gen:
                    self._logged_in = False
                    await self._login_unlocked()
            response = await self._client.request(
                method,
                path,
                params=params,
                content=content,
                headers=req_headers,
            )
        if response.status_code >= 400:
            raise MirthApiError(
                f"{method} {path} failed",
                status_code=response.status_code,
                body=response.text[:1000],
                method=method,
                path=path,
            )
        return response

    async def get_server_about(self) -> dict[str, Any]:
        response = await self.request("GET", ApiPaths.SERVER_ABOUT, accept="application/json")
        data = _as_json(response)
        return _normalize_map(data)

    async def get_server_status(self) -> dict[str, Any]:
        response = await self.request("GET", ApiPaths.SERVER_STATUS, accept="application/json")
        data = _as_json(response)
        if isinstance(data, dict) and "int" in data and len(data) == 1:
            code = data["int"]
            return {"status_code": int(code), "running": int(code) == 0}
        if isinstance(data, (int, str)) and str(data).isdigit():
            code = int(data)
            return {"status_code": code, "running": code == 0}
        if isinstance(data, dict):
            return data
        return {"raw": data}

    async def get_system_info(self) -> dict[str, Any]:
        response = await self.request("GET", ApiPaths.SYSTEM_INFO, accept="application/json")
        return _normalize_map(_as_json(response))

    async def list_channels(self) -> list[dict[str, Any]]:
        response = await self.request("GET", ApiPaths.CHANNELS, accept="application/json")
        data = _as_json(response)
        return _normalize_list(data, "channel")

    async def list_channel_summaries(self) -> list[dict[str, str]]:
        """Lightweight channel ID/name list via GET /api/channels/idsAndNames (no XML dump)."""
        response = await self.request(
            "GET",
            ApiPaths.CHANNELS_IDS_AND_NAMES,
            accept="application/json",
        )
        data = _as_json(response)
        return _parse_ids_and_names(data)

    async def get_channel_xml(self, channel_id: str) -> str:
        response = await self.request(
            "GET",
            channel_path(channel_id),
            accept="application/xml",
        )
        return response.text

    async def get_channel_statuses(self) -> list[dict[str, Any]]:
        response = await self.request(
            "GET",
            ApiPaths.CHANNELS_STATUSES,
            accept="application/json",
            params={"includeUndeployed": "true"},
        )
        data = _as_json(response)
        for key in STATUS_LIST_KEYS:
            items = _normalize_list(data, key)
            if items:
                return items
        return []

    async def get_channel_statistics(self, channel_id: str) -> dict[str, Any]:
        response = await self.request(
            "GET",
            channel_statistics_path(channel_id),
            accept="application/json",
        )
        data = _as_json(response)
        if isinstance(data, dict) and "channelStatistics" in data:
            inner = data["channelStatistics"]
            return inner if isinstance(inner, dict) else {"channelStatistics": inner}
        return data if isinstance(data, dict) else {"raw": data}

    async def search_messages(
        self,
        channel_id: str,
        *,
        status: str | None = "ERROR",
        limit: int = 20,
        offset: int = 0,
        include_content: bool = True,
        start_date: str | None = None,
        end_date: str | None = None,
        text_search: str | None = None,
        statuses: list[str] | tuple[str, ...] | None = None,
        params: list[tuple[str, str]] | None = None,
    ) -> list[dict[str, Any]]:
        """GET channel messages. Prefer ``params`` from MessageQueryFilters (ADR-0012)."""
        if params is None:
            query: list[tuple[str, str]] = [
                ("limit", str(limit)),
                ("offset", str(offset)),
                ("includeContent", "true" if include_content else "false"),
            ]
            if start_date:
                query.append(("startDate", start_date))
            if end_date:
                query.append(("endDate", end_date))
            if text_search:
                query.append(("textSearch", text_search))
            status_values = list(statuses or ([] if status is None else [status]))
            for value in status_values:
                if value:
                    query.append(("status", str(value)))
            params = query
        response = await self.request(
            "GET",
            messages_path(channel_id),
            accept="application/json",
            params=params,
        )
        data = _as_json(response)
        return parse_message_list_payload(data)

    async def count_messages(
        self,
        channel_id: str,
        *,
        params: list[tuple[str, str]] | None = None,
    ) -> int:
        """GET ``/api/channels/{id}/messages/count`` with Mirth-safe filter params."""
        response = await self.request(
            "GET",
            messages_count_path(channel_id),
            accept="application/json",
            params=params or [],
        )
        data = _as_json(response)
        return parse_message_count_payload(data)

    async def get_message(self, channel_id: str, message_id: str) -> dict[str, Any]:
        response = await self.request(
            "GET",
            message_path(channel_id, message_id),
            accept="application/json",
        )
        data = _as_json(response)
        if isinstance(data, dict) and "message" in data and isinstance(data["message"], dict):
            return data
        if isinstance(data, dict):
            return {"message": data}
        return {"message": {"raw": data}}

    async def list_events(self, *, limit: int = 20, offset: int = 0) -> list[dict[str, Any]]:
        """GET ``/api/events`` (server event log; not channel messages).

        Mirth Connect / OIE ``EventServlet`` paginate with ``limit`` + ``offset``
        (not ``maxResults``). Cap and slice client-side so a ignored/wrong
        query still cannot flood the MCP caller.
        """
        capped = max(1, min(int(limit), 200))
        params: dict[str, Any] = {"limit": capped}
        if offset:
            params["offset"] = max(0, int(offset))
        response = await self.request(
            "GET",
            ApiPaths.EVENTS,
            accept="application/json",
            params=params,
        )
        data = _as_json(response)
        items: list[dict[str, Any]] = []
        for key in ("event", "events", "list"):
            found = _normalize_list(data, key)
            if found:
                items = found
                break
        if not items and isinstance(data, list):
            items = [item for item in data if isinstance(item, dict)]
        return items[:capped]

    async def list_server_logs(
        self,
        *,
        fetch_size: int = 50,
        last_log_id: int | None = None,
    ) -> list[dict[str, Any]]:
        """GET ``/api/extensions/serverlog/`` (Server Log plugin; not mirth.log files).

        Query params are ``fetchSize`` + ``lastLogId`` per Mirth ``ServerLogServletInterface``.
        Always slice client-side: the server does not hard-cap ``fetchSize``.

        Mirth 4.5.2 JSON often wraps rows as::

            {"list": {"com.mirth.connect.plugins.serverlog.ServerLogItem": [ ... ]}}

        Unrecognized non-empty envelopes raise ``MirthApiError`` so callers do not
        mistake a parse failure for "zero log lines".
        """
        capped = max(1, min(int(fetch_size), 100))
        params: dict[str, Any] = {"fetchSize": capped}
        if last_log_id is not None:
            params["lastLogId"] = int(last_log_id)
        response = await self.request(
            "GET",
            ApiPaths.SERVER_LOG,
            accept="application/json",
            params=params,
        )
        data = _as_json(response)
        items, err = parse_server_log_payload(data)
        if err:
            # Do not attach raw log JSON (may contain PHI) to the exception body.
            shape = _payload_shape_summary(data)
            raise MirthApiError(
                err, status_code=response.status_code, body=f"payload_shape={shape}"
            )
        return items[:capped]

    async def list_code_templates(self) -> list[dict[str, Any]]:
        response = await self.request(
            "GET",
            ApiPaths.CODE_TEMPLATE_LIBRARIES,
            accept="application/json",
            params={"includeCodeTemplates": "true"},
        )
        data = _as_json(response)
        libraries = _normalize_list(data, "codeTemplateLibrary")
        # Normalize nested codeTemplate list on each library (XStream map/list shapes).
        for library in libraries:
            nested = library.get("codeTemplates")
            if nested is None and "codeTemplate" in library:
                templates = _normalize_list(library, "codeTemplate")
            elif isinstance(nested, dict):
                templates = _normalize_list(nested, "codeTemplate")
            elif isinstance(nested, list):
                templates = [item for item in nested if isinstance(item, dict)]
            else:
                templates = _normalize_list(library, "codeTemplate")
            library["codeTemplates"] = templates
        return libraries

    async def get_configuration_map(self) -> dict[str, Any]:
        response = await self.request("GET", ApiPaths.CONFIG_MAP, accept="application/json")
        data = _as_json(response)
        return data if isinstance(data, dict) else {"raw": data}

    async def get_global_scripts_xml(self) -> str:
        """GET ``/api/server/globalScripts`` as XStream ``<map>`` XML."""
        response = await self.request(
            "GET",
            ApiPaths.GLOBAL_SCRIPTS,
            accept="application/xml",
        )
        return response.text

    async def update_global_scripts(self, xml: bytes | str) -> bool:
        """PUT the full globalScripts map (DEV only)."""
        self._require_dev_mutation("update_global_scripts")
        payload = xml.encode("utf-8") if isinstance(xml, str) else xml
        response = await self.request(
            "PUT",
            ApiPaths.GLOBAL_SCRIPTS,
            content=payload,
            headers={"Content-Type": "application/xml"},
            accept="application/json, text/plain, application/xml, */*",
        )
        # Mirth/OIE often returns 204 No Content on success.
        if response.status_code in {200, 204}:
            return True
        return _as_bool(response)

    async def export_channel_xml(self, channel_id: str) -> bytes:
        xml = await self.get_channel_xml(channel_id)
        return xml.encode("utf-8")

    def _require_dev_mutation(self, operation: str) -> None:
        """Defense-in-depth: mutating REST calls only under DEV policy."""
        if self.profile.policy != PolicyProfile.DEV:
            raise PermissionError(
                f"Refusing {operation}: MirthClient mutations require DEV policy "
                f"(active={self.profile.policy.value}, target={self.profile.key})"
            )

    async def update_channel(
        self,
        channel_id: str,
        xml: bytes | str,
        *,
        override: bool = False,
    ) -> bool:
        self._require_dev_mutation("update_channel")
        payload = xml.encode("utf-8") if isinstance(xml, str) else xml
        response = await self.request(
            "PUT",
            channel_path(channel_id),
            content=payload,
            headers={"Content-Type": "application/xml"},
            params={"override": "true" if override else "false"},
            accept="application/json, text/plain, application/xml, */*",
        )
        return _as_bool(response)

    async def create_channel(self, xml: bytes | str) -> bool:
        self._require_dev_mutation("create_channel")
        payload = xml.encode("utf-8") if isinstance(xml, str) else xml
        response = await self.request(
            "POST",
            ApiPaths.CHANNELS,
            content=payload,
            headers={"Content-Type": "application/xml"},
            accept="application/json, text/plain, application/xml, */*",
        )
        return _as_bool(response)

    async def get_code_template_xml(self, template_id: str) -> str:
        response = await self.request(
            "GET",
            code_template_path(template_id),
            accept="application/xml",
        )
        return response.text

    async def get_code_template_library_xml(
        self, library_id: str, *, include_code_templates: bool = True
    ) -> str:
        response = await self.request(
            "GET",
            code_template_library_path(library_id),
            accept="application/xml",
            params={
                "includeCodeTemplates": "true" if include_code_templates else "false"
            },
        )
        return response.text

    async def update_code_template(
        self,
        template_id: str,
        xml: bytes | str,
        *,
        override: bool = False,
    ) -> bool:
        self._require_dev_mutation("update_code_template")
        payload = xml.encode("utf-8") if isinstance(xml, str) else xml
        response = await self.request(
            "PUT",
            code_template_path(template_id),
            content=payload,
            headers={"Content-Type": "application/xml"},
            params={"override": "true" if override else "false"},
            accept="application/json, text/plain, application/xml, */*",
        )
        return _as_bool(response)

    async def create_or_update_code_template(
        self,
        template_id: str,
        xml: bytes | str,
        *,
        override: bool = True,
    ) -> bool:
        """PUT a single code template (creates when the id is new)."""
        return await self.update_code_template(template_id, xml, override=override)

    async def replace_code_template_libraries(
        self,
        libraries_xml: bytes | str,
        *,
        override: bool = True,
    ) -> bool:
        """Replace the full set of code template libraries (PUT /codeTemplateLibraries).

        ``libraries_xml`` should be a single ``<codeTemplateLibrary>`` or a ``<list>``
        of libraries. Prefer :meth:`bulk_update_code_templates` when also creating
        template bodies.
        """
        self._require_dev_mutation("replace_code_template_libraries")
        payload = libraries_xml.encode("utf-8") if isinstance(libraries_xml, str) else libraries_xml
        response = await self.request(
            "PUT",
            ApiPaths.CODE_TEMPLATE_LIBRARIES,
            content=payload,
            headers={"Content-Type": "application/xml"},
            params={"override": "true" if override else "false"},
            accept="application/json, text/plain, application/xml, */*",
        )
        return _as_bool(response)

    async def bulk_update_code_templates(
        self,
        *,
        libraries_xml: str,
        updated_code_templates_xml: str,
        removed_library_ids_xml: str = "<set/>",
        removed_code_template_ids_xml: str = "<set/>",
        override: bool = True,
    ) -> dict[str, Any]:
        """POST multipart ``/codeTemplateLibraries/_bulkUpdate`` (create/update templates)."""
        self._require_dev_mutation("bulk_update_code_templates")
        await self._ensure_session()
        files = {
            "libraries": (None, libraries_xml, "application/xml"),
            "updatedCodeTemplates": (None, updated_code_templates_xml, "application/xml"),
            "removedLibraryIds": (None, removed_library_ids_xml, "application/xml"),
            "removedCodeTemplateIds": (None, removed_code_template_ids_xml, "application/xml"),
        }
        path = f"{ApiPaths.CODE_TEMPLATE_LIBRARIES}/_bulkUpdate"
        params = {"override": "true" if override else "false"}
        headers = {
            self.defaults.csrf_header_name: self.defaults.csrf_header_value,
            "Accept": "application/json, application/xml, */*",
        }
        session_gen = self._session_generation
        response = await self._client.post(path, files=files, params=params, headers=headers)
        if self._should_relogin(response):
            async with self._login_lock:
                if self._session_generation == session_gen:
                    self._logged_in = False
                    await self._login_unlocked()
            response = await self._client.post(
                path, files=files, params=params, headers=headers
            )
        if response.status_code >= 400:
            raise MirthApiError(
                f"bulk_update_code_templates failed: {response.text[:300]}",
                status_code=response.status_code,
                body=response.text[:1000],
            )
        try:
            data = response.json()
            return data if isinstance(data, dict) else {"raw": data}
        except Exception:  # noqa: BLE001
            return {"raw": response.text}

    async def deploy_channel(self, channel_id: str, *, return_errors: bool = True) -> None:
        self._require_dev_mutation("deploy_channel")
        await self.request(
            "POST",
            channel_deploy_path(channel_id),
            params={"returnErrors": "true" if return_errors else "false"},
            accept="application/json, application/xml, */*",
        )

    async def undeploy_channel(self, channel_id: str, *, return_errors: bool = True) -> None:
        self._require_dev_mutation("undeploy_channel")
        await self.request(
            "POST",
            channel_undeploy_path(channel_id),
            params={"returnErrors": "true" if return_errors else "false"},
            accept="application/json, application/xml, */*",
        )

    async def deploy_channels(
        self, channel_ids: list[str], *, return_errors: bool = True
    ) -> None:
        self._require_dev_mutation("deploy_channels")
        if len(channel_ids) == 1:
            await self.deploy_channel(channel_ids[0], return_errors=return_errors)
            return
        await self.request(
            "POST",
            f"{ApiPaths.CHANNELS}/_deploy",
            content=_guid_set_xml(channel_ids),
            headers={"Content-Type": "application/xml"},
            params={"returnErrors": "true" if return_errors else "false"},
            accept="application/json, application/xml, */*",
        )

    async def undeploy_channels(
        self, channel_ids: list[str], *, return_errors: bool = True
    ) -> None:
        self._require_dev_mutation("undeploy_channels")
        if len(channel_ids) == 1:
            await self.undeploy_channel(channel_ids[0], return_errors=return_errors)
            return
        await self.request(
            "POST",
            f"{ApiPaths.CHANNELS}/_undeploy",
            content=_guid_set_xml(channel_ids),
            headers={"Content-Type": "application/xml"},
            params={"returnErrors": "true" if return_errors else "false"},
            accept="application/json, application/xml, */*",
        )

    async def control_channel(
        self,
        channel_id: str,
        action: str,
        *,
        return_errors: bool = True,
    ) -> None:
        self._require_dev_mutation("control_channel")
        allowed = {"start", "stop", "pause", "resume", "halt"}
        if action not in allowed:
            raise MirthApiError(f"Unsupported control action: {action}")
        await self.request(
            "POST",
            channel_control_path(channel_id, action),
            params={"returnErrors": "true" if return_errors else "false"},
            accept="application/json, application/xml, */*",
        )

    async def get_ssl_certificates(self) -> dict[str, Any]:
        """Best-effort probe for Mirth SSL Manager certificate inventory.

        Returns ``{"available": False, "certificates": [], "detail": ...}`` without
        raising when the SSL extension is absent or restricted (HTTP 403/404/405).
        """
        certs: list[dict[str, Any]] = []
        source_paths: list[str] = []
        errors: list[str] = []

        try:
            resp = await self.request(
                "GET",
                ApiPaths.SSL_CERTIFICATES,
                accept="application/json, application/xml, */*",
            )
            data = _as_json(resp)
            certs.extend(_parse_ssl_cert_payload(data, default_store="unknown"))
            source_paths.append(ApiPaths.SSL_CERTIFICATES)
            return {
                "available": True,
                "source_paths": source_paths,
                "certificates": certs,
                "detail": None,
            }
        except MirthApiError as exc:
            if exc.status_code not in {403, 404, 405, 501}:
                return {
                    "available": False,
                    "source_paths": [],
                    "certificates": [],
                    "detail": exc.format_summary(),
                }
            errors.append(exc.format_summary())

        for path, store_label in (
            (ApiPaths.SSL_KEYSTORE, "local"),
            (ApiPaths.SSL_TRUSTSTORE, "trusted"),
        ):
            try:
                resp = await self.request(
                    "GET",
                    path,
                    accept="application/json, application/xml, */*",
                )
                data = _as_json(resp)
                certs.extend(_parse_ssl_cert_payload(data, default_store=store_label))
                source_paths.append(path)
            except MirthApiError as exc:
                errors.append(exc.format_summary())

        if source_paths:
            return {
                "available": True,
                "source_paths": source_paths,
                "certificates": certs,
                "detail": "; ".join(errors) if errors else None,
            }
        return {
            "available": False,
            "source_paths": [],
            "certificates": [],
            "detail": (
                "SSL Manager REST endpoint unavailable on this server "
                f"({'; '.join(errors) if errors else 'no response'})."
            ),
        }


def _parse_cert_expiry(raw_val: Any) -> str | None:
    if raw_val is None or raw_val == "":
        return None
    if isinstance(raw_val, (int, float)):
        secs = raw_val / 1000.0 if raw_val > 1e12 else float(raw_val)
        return datetime.fromtimestamp(secs, tz=UTC).isoformat().replace("+00:00", "Z")
    text = str(raw_val).strip()
    if not text:
        return None
    if text.isdigit():
        num = int(text)
        secs = num / 1000.0 if num > 1e12 else float(num)
        return datetime.fromtimestamp(secs, tz=UTC).isoformat().replace("+00:00", "Z")
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC).isoformat().replace("+00:00", "Z")
    except ValueError:
        return text


def _extract_pem_expiry(pem_text: str) -> str | None:
    if "BEGIN CERTIFICATE" not in pem_text:
        return None
    try:
        cert = x509.load_pem_x509_certificate(pem_text.encode("utf-8"))
        return cert.not_valid_after_utc.isoformat().replace("+00:00", "Z")
    except Exception:  # noqa: BLE001 - malformed PEM ignored gracefully
        return None


def _parse_ssl_cert_payload(data: Any, *, default_store: str) -> list[dict[str, Any]]:
    """Extract normalized {alias, store, not_after, subject, issuer} rows from SSL API payloads."""
    if not data:
        return []
    rows: list[dict[str, Any]] = []

    def _handle_entry(alias_hint: str, obj: Any) -> None:
        if isinstance(obj, str):
            pem_exp = _extract_pem_expiry(obj)
            if alias_hint:
                rows.append(
                    {
                        "alias": alias_hint,
                        "store": default_store,
                        "not_after": pem_exp,
                        "subject": None,
                        "issuer": None,
                    }
                )
            return
        if not isinstance(obj, dict):
            return
        alias = str(obj.get("alias") or obj.get("name") or alias_hint or "").strip()
        if not alias:
            return
        raw_store = str(obj.get("store") or obj.get("type") or default_store).strip().lower()
        if any(tok in raw_store for tok in ("key", "local", "private", "client", "identity")):
            store = "local"
        elif any(tok in raw_store for tok in ("trust", "public", "ca", "server")):
            store = "trusted"
        else:
            store = default_store
        not_after = _parse_cert_expiry(
            obj.get("notAfter")
            or obj.get("not_after")
            or obj.get("validTo")
            or obj.get("expirationDate")
            or obj.get("expiresAt")
            or obj.get("expiry")
        )
        pem_val = obj.get("pem") or obj.get("certificate") or obj.get("encoded")
        if not_after is None and isinstance(pem_val, str):
            not_after = _extract_pem_expiry(pem_val)
        rows.append(
            {
                "alias": alias,
                "store": store,
                "not_after": not_after,
                "subject": str(obj["subject"]) if obj.get("subject") else None,
                "issuer": str(obj["issuer"]) if obj.get("issuer") else None,
            }
        )

    if isinstance(data, list):
        for item in data:
            _handle_entry("", item)
        return rows

    if isinstance(data, dict):
        # XStream <map><entry><string>alias</string>...</entry></map>
        if "map" in data and isinstance(data["map"], dict):
            normalized = _normalize_map(data)
            for k, v in normalized.items():
                _handle_entry(str(k), v)
            return rows
        for list_key in ("certificates", "list", "entries", "items"):
            val = data.get(list_key)
            if isinstance(val, list):
                for item in val:
                    _handle_entry("", item)
                return rows
            if isinstance(val, dict):
                return _parse_ssl_cert_payload(val, default_store=default_store)
        if any(k in data for k in ("alias", "name")):
            _handle_entry("", data)
            return rows
        # Dict keyed by alias -> cert metadata or PEM string
        for k, v in data.items():
            if isinstance(v, (dict, str)):
                _handle_entry(str(k), v)
    return rows


def _guid_set_xml(ids: list[str]) -> bytes:
    """XStream Set<String> body expected by OIE/Mirth bulk deploy/undeploy."""
    root = etree.Element("set")
    for channel_id in ids:
        node = etree.SubElement(root, "string")
        node.text = channel_id
    return etree.tostring(root, encoding="utf-8", xml_declaration=True)


def _as_bool(response: httpx.Response) -> bool:
    text = (response.text or "").strip().lower()
    if text in {"true", "1", "yes"}:
        return True
    if text in {"false", "0", "no"}:
        return False
    data = _as_json(response)
    if isinstance(data, bool):
        return data
    if isinstance(data, dict) and "boolean" in data:
        return str(data["boolean"]).lower() in {"true", "1"}
    # Mirth often returns 204/empty on success for some endpoints; treat 2xx empty as True.
    if response.status_code < 300 and not text:
        return True
    return bool(data)


def _as_json(response: httpx.Response) -> Any:
    text = (response.text or "").strip()
    if response.status_code == 204 or not text:
        return None
    content_type = response.headers.get("content-type", "")
    if "json" in content_type or text.startswith("{") or text.startswith("["):
        try:
            return response.json()
        except ValueError:
            return {"raw": text}
    if text.startswith("<"):
        root = fromstring_safe(text.encode("utf-8"))
        return _element_to_plain(root)
    if text.isdigit():
        return int(text)
    return {"raw": text}


def _parse_ids_and_names(data: Any) -> list[dict[str, str]]:
    """Parse Mirth/OIE /api/channels/idsAndNames across JSON map and XStream entry shapes."""
    if not data:
        return []
    if isinstance(data, list):
        out: list[dict[str, str]] = []
        for item in data:
            if isinstance(item, dict) and item.get("id"):
                out.append({"id": str(item["id"]), "name": str(item.get("name") or "")})
        return out
    if not isinstance(data, dict):
        return []

    # XStream wrapper: {"map": {"entry": [{"string": [id, name]}, ...]}}
    inner = data.get("map") if "map" in data and len(data) == 1 else data
    if not inner:
        return []
    if isinstance(inner, dict) and "entry" in inner:
        entries = inner["entry"]
        if isinstance(entries, dict):
            entries = [entries]
        if isinstance(entries, list):
            parsed: list[dict[str, str]] = []
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                pair = entry.get("string")
                if isinstance(pair, list) and len(pair) >= 2:
                    parsed.append({"id": str(pair[0]), "name": str(pair[1])})
                elif "key" in entry and "value" in entry:
                    parsed.append({"id": str(entry["key"]), "name": str(entry["value"])})
            return parsed

    # Standard Jackson/Mirth JSON object: {"<channel_uuid>": "<channel_name>", ...}
    if isinstance(inner, dict):
        return [
            {"id": str(k), "name": str(v) if v is not None else ""}
            for k, v in inner.items()
            if k and not isinstance(v, (dict, list))
        ]
    return []


def _normalize_list(data: Any, singular_key: str) -> list[dict[str, Any]]:
    if data is None:
        return []
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        if singular_key in data:
            value = data[singular_key]
            if value is None:
                return []
            if isinstance(value, list):
                return [item for item in value if isinstance(item, dict)]
            if isinstance(value, dict):
                return [value]
        if "list" in data:
            return _normalize_list(data["list"], singular_key)
    return []


def parse_message_list_payload(data: Any) -> list[dict[str, Any]]:
    """Unwrap Mirth message list envelopes (single object or list under ``message``)."""
    items = _normalize_list(data, "message")
    if items:
        return items
    # FQCN / nested list wrappers without the short ``message`` alias.
    unwrapped = unwrap_xstream_list(
        data, type_suffixes=("message", "Message", "connectorMessage")
    )
    return [item for item in unwrapped if isinstance(item, dict)]


def parse_message_count_payload(data: Any) -> int:
    """Normalize Mirth ``/messages/count`` bodies (int, string, or tiny map)."""
    if isinstance(data, bool):
        raise MirthApiError("Unexpected boolean message count payload")
    if isinstance(data, int):
        return data
    if isinstance(data, float) and data.is_integer():
        return int(data)
    if isinstance(data, str) and data.strip().isdigit():
        return int(data.strip())
    if isinstance(data, dict):
        for key in ("long", "int", "count", "value"):
            if key in data:
                return parse_message_count_payload(data[key])
        if len(data) == 1:
            return parse_message_count_payload(next(iter(data.values())))
    raise MirthApiError(
        f"Unrecognized messages/count payload shape: {_payload_shape_summary(data)}"
    )


_SERVER_LOG_TYPE_SUFFIXES = (
    "serverLogItem",
    "ServerLogItem",
    "serverLog",
)


def _looks_like_server_log_item(item: dict[str, Any]) -> bool:
    """True when dict has ServerLogItem fields (not a nested XStream type envelope)."""
    if any("." in str(key) for key in item):
        # FQCN-keyed envelope mistaken for a row.
        return False
    return any(
        key in item
        for key in (
            "message",
            "threadName",
            "thread_name",
            "level",
            "category",
            "lineNumber",
            "line_number",
            "date",
            "throwableInformation",
            "id",
        )
    )


def unwrap_xstream_list(
    data: Any,
    *,
    type_suffixes: tuple[str, ...] = (),
    _depth: int = 0,
) -> list[dict[str, Any]]:
    """Unwrap Mirth/OIE JSON list envelopes including FQCN type keys."""
    if _depth > 8 or data is None:
        return []
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if not isinstance(data, dict):
        return []

    for wrap in ("list", "linked-list", "linkedList"):
        if wrap in data:
            return unwrap_xstream_list(
                data[wrap], type_suffixes=type_suffixes, _depth=_depth + 1
            )

    for key in type_suffixes:
        if key in data:
            return unwrap_xstream_list(
                data[key], type_suffixes=type_suffixes, _depth=_depth + 1
            )

    # Single-key FQCN / class alias: {"com...ServerLogItem": [...]} or short alias.
    if len(data) == 1:
        key = next(iter(data.keys()))
        value = data[key]
        key_s = str(key)
        suffix_hit = any(
            key_s == suffix or key_s.endswith(suffix) for suffix in type_suffixes
        )
        if isinstance(value, (list, dict)) and ("." in key_s or suffix_hit):
            return unwrap_xstream_list(
                value, type_suffixes=type_suffixes, _depth=_depth + 1
            )

    if _looks_like_server_log_item(data):
        return [data]
    return []


def _payload_shape_summary(data: Any) -> str:
    """Safe envelope summary for errors (keys/types only; no message bodies)."""
    if data is None:
        return "null"
    if isinstance(data, list):
        return f"list(len={len(data)})"
    if isinstance(data, dict):
        parts: list[str] = []
        for key, value in list(data.items())[:8]:
            if isinstance(value, list):
                parts.append(f"{key}:list({len(value)})")
            elif isinstance(value, dict):
                inner = ",".join(str(k) for k in list(value.keys())[:6])
                parts.append(f"{key}:dict({inner})")
            else:
                parts.append(f"{key}:{type(value).__name__}")
        more = "" if len(data) <= 8 else f",+{len(data) - 8}"
        return "{" + ";".join(parts) + more + "}"
    return type(data).__name__


def _is_empty_server_log_payload(data: Any) -> bool:
    if data is None or data == {} or data == [] or data == "":
        return True
    if isinstance(data, dict) and set(data.keys()) <= {"list", "linked-list", "linkedList"}:
        inner = data.get("list")
        if inner is None:
            inner = data.get("linked-list", data.get("linkedList"))
        if inner in (None, {}, [], ""):
            return True
        if isinstance(inner, dict) and not inner:
            return True
        # Empty typed envelope: {"list": {"com...ServerLogItem": []}}
        if isinstance(inner, dict) and len(inner) == 1:
            only = next(iter(inner.values()))
            if only in (None, {}, [], ""):
                return True
    return False


def parse_server_log_payload(data: Any) -> tuple[list[dict[str, Any]], str | None]:
    """Parse Server Log JSON into rows.

    Returns ``(items, error)``. ``error`` is set when the payload is non-empty but
    cannot be recognized as log rows (avoids silent zero-count from envelope bugs).
    """
    if _is_empty_server_log_payload(data):
        return [], None
    items = unwrap_xstream_list(data, type_suffixes=_SERVER_LOG_TYPE_SUFFIXES)
    if items and all(_looks_like_server_log_item(item) for item in items):
        return items, None
    if not items:
        return [], (
            "Unrecognized Server Log JSON envelope "
            "(expected list of ServerLogItem, including "
            "list.com.mirth.connect.plugins.serverlog.ServerLogItem)"
        )
    return [], (
        "Unrecognized Server Log JSON envelope: unwrapped rows missing "
        "ServerLogItem fields (id/message/threadName/level)"
    )


def _normalize_map(data: Any) -> dict[str, Any]:
    if data is None:
        return {}
    if isinstance(data, dict) and "map" in data:
        entries = data["map"]
        if isinstance(entries, dict) and "entry" in entries:
            entry_val = entries["entry"]
            items = entry_val if isinstance(entry_val, list) else [entry_val]
            result: dict[str, Any] = {}
            for item in items:
                if not isinstance(item, dict):
                    continue
                if "string" in item:
                    string_val = item["string"]
                    if isinstance(string_val, list) and len(string_val) >= 2:
                        result[str(string_val[0])] = string_val[1]
                    elif isinstance(string_val, str):
                        others = {k: v for k, v in item.items() if k != "string"}
                        result[string_val] = next(iter(others.values()), None) if others else None
            return result
        if isinstance(entries, dict):
            return {str(k): v for k, v in entries.items()}
    if isinstance(data, dict):
        return data
    return {"raw": data}


def _element_to_plain(elem: etree._Element) -> Any:
    children = list(elem)
    if not children:
        return (elem.text or "").strip()
    result: dict[str, Any] = {}
    for child in children:
        tag = local_name(child.tag)
        value = _element_to_plain(child)
        if tag in result:
            existing = result[tag]
            if not isinstance(existing, list):
                result[tag] = [existing]
            result[tag].append(value)
        else:
            result[tag] = value
    return result
