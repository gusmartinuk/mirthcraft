"""Mirth / OIE REST API path constants and compatibility helpers."""

from __future__ import annotations

from urllib.parse import quote


class ApiPaths:
    """Paths relative to the server base URL (no trailing slash on base)."""

    LOGIN = "/api/users/_login"
    LOGOUT = "/api/users/_logout"
    SERVER_ABOUT = "/api/server/about"
    SERVER_STATUS = "/api/server/status"
    CHANNELS = "/api/channels"
    CHANNELS_IDS_AND_NAMES = "/api/channels/idsAndNames"
    CHANNEL = "/api/channels/{channel_id}"
    CHANNELS_STATUSES = "/api/channels/statuses"
    CHANNEL_STATISTICS = "/api/channels/{channel_id}/statistics"
    MESSAGES = "/api/channels/{channel_id}/messages"
    MESSAGES_COUNT = "/api/channels/{channel_id}/messages/count"
    MESSAGE = "/api/channels/{channel_id}/messages/{message_id}"
    CODE_TEMPLATES = "/api/codeTemplates"
    CODE_TEMPLATE = "/api/codeTemplates/{template_id}"
    CODE_TEMPLATE_LIBRARIES = "/api/codeTemplateLibraries"
    CODE_TEMPLATE_LIBRARY = "/api/codeTemplateLibraries/{library_id}"
    CONFIG_MAP = "/api/server/configurationMap"
    GLOBAL_SCRIPTS = "/api/server/globalScripts"
    EVENTS = "/api/events"
    SERVER_LOG = "/api/extensions/serverlog/"
    SSL_CERTIFICATES = "/api/extensions/ssl/certificates"
    SSL_KEYSTORE = "/api/extensions/ssl/keyStore"
    SSL_TRUSTSTORE = "/api/extensions/ssl/trustStore"
    SYSTEM_INFO = "/api/system/info"
    SYSTEM_STATS = "/api/system/stats"


def _q(value: str) -> str:
    return quote(str(value), safe="")


def channel_path(channel_id: str) -> str:
    return ApiPaths.CHANNEL.format(channel_id=_q(channel_id))


def channel_statistics_path(channel_id: str) -> str:
    return ApiPaths.CHANNEL_STATISTICS.format(channel_id=_q(channel_id))


def messages_path(channel_id: str) -> str:
    return ApiPaths.MESSAGES.format(channel_id=_q(channel_id))


def messages_count_path(channel_id: str) -> str:
    return ApiPaths.MESSAGES_COUNT.format(channel_id=_q(channel_id))


def message_path(channel_id: str, message_id: str) -> str:
    return ApiPaths.MESSAGE.format(channel_id=_q(channel_id), message_id=_q(message_id))


def code_template_path(template_id: str) -> str:
    return ApiPaths.CODE_TEMPLATE.format(template_id=_q(template_id))


def code_template_library_path(library_id: str) -> str:
    return ApiPaths.CODE_TEMPLATE_LIBRARY.format(library_id=_q(library_id))


def channel_deploy_path(channel_id: str) -> str:
    return f"{channel_path(channel_id)}/_deploy"


def channel_undeploy_path(channel_id: str) -> str:
    return f"{channel_path(channel_id)}/_undeploy"


def channel_control_path(channel_id: str, action: str) -> str:
    return f"{channel_path(channel_id)}/_{action}"
