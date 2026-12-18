# Copyright (c) 2025, ETH Zurich. All rights reserved.
#
# Please, refer to the LICENSE file in the root directory.
# SPDX-License-Identifier: BSD-3-Clause

from enum import Enum
import json
import re
import logging

from functools import wraps
from fastapi import Request
from starlette_context import context
from starlette_context.header_keys import HeaderKeys

# The actual tracing logger
tracing_logger = logging.getLogger("f7t_v2_tracing_log")


# Wrapper
def tracing_log_method(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        if tracing_logger is None:
            return
        else:
            func(*args, **kwargs)

    return wrapper


# Put key-value pair into context data map
def set_tracing_data(key: str, value: str) -> None:
    if context.exists():
        context[key] = value


# Retrieve value from context data map, return empty string if key does not exist
# (or there is no request context, e.g. in background health checks)
def get_tracing_data(key: str) -> str:
    if context.exists() and key in context:
        return context[key]
    return ""


# Get detailed backend logging list
def get_tracing_backend_log() -> list | None:
    if context.exists() and "backend" in context:
        try:
            return json.loads(get_tracing_data("backend"))
        except (json.JSONDecodeError, TypeError):
            return None
    else:
        return None


# Append an entry to the backend logging list in the context data map
def _append_tracing_backend_log(entry: dict) -> None:
    backend_log = get_tracing_backend_log() or []
    backend_log.append(entry)
    set_tracing_data("backend", json.dumps(backend_log))


# Append command and exit status into the backend logging list
def log_backend_command(command: str, exit_status: int) -> None:
    _append_tracing_backend_log({"command": command, "exit_status": str(exit_status)})


# Append url and response status into the backend logging list
def log_backend_http_scheduler(url: str, response_status: int) -> None:
    _append_tracing_backend_log({"url": url, "response_status": str(response_status)})


class Log_operation(Enum):
    Request = "Requesting"
    Response = "Responding"


@tracing_log_method
def tracing_log_middleware(
    operation: Log_operation,
    request: Request,
    username: str,
    status_code: int,
    headers_to_trace: list,
) -> None:
    # Get URL
    url_path = request.scope["path"]
    root_path = request.scope["root_path"]
    # Normalize endpoint: remove prefix from root path, added by any API gateway
    endpoint = url_path.removeprefix(root_path) if root_path != "" else url_path

    if url_path.find("/status/liveness") != -1:
        return  # Skip logging for liveness endpoint

    # Initialize logging data
    resource = ""
    system_name = ""
    # Extract data from endpoint format "/resource/system/..."
    if match := re.search(r"^\/([^\/\s]+)\/([^\/\s]+)\/(.*)$", endpoint, re.IGNORECASE):
        resource = match.group(1)
        system_name = match.group(2)
    # Extract data from endpoint format "/resource/..."
    elif match := re.search(r"^\/([^\/\s]+)\/(.*)$", endpoint, re.IGNORECASE):
        resource = match.group(1)

    # Compose logging data packet
    log_data = {}
    log_data["username"] = username
    if system_name != "":
        log_data["system_name"] = system_name
    log_data["message"] = f"{operation.value}: {endpoint}"
    log_data["endpoint"] = endpoint
    log_data["resource"] = resource
    log_data["http_request_method"] = request.method
    log_data["http_response_status_code"] = status_code
    log_data["correlation_id"] = get_tracing_data(HeaderKeys.correlation_id)
    log_data["request_id"] = get_tracing_data(HeaderKeys.request_id)

    for header in headers_to_trace:
        if header["input"] in request.headers:
            log_data[header["output"]] = request.headers[header["input"]]

    # Get backend log if any
    backend = get_tracing_backend_log()
    if backend is not None:
        log_data["backend"] = backend
    # Write log
    tracing_logger.info(log_data)
