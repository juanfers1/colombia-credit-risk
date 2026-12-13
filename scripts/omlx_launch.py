"""Start oMLX with FastAPI's telemetry check aware of opentelemetry 1.46's renamed logs module.

A workaround for the local server, not part of the evaluation. oMLX 0.8.5 (Homebrew) ships
FastAPI 0.165.1, which treats a telemetry provider as unconfigured only if its class is in a
fixed list naming opentelemetry._logs._internal.ProxyLoggerProvider. opentelemetry-api 1.46.0
moved that class to opentelemetry.logs._internal, so FastAPI switches telemetry on and every
request fails with HTTP 500. This adds the new name to the list in this process only; the
installation is not modified. Run it with oMLX's own interpreter, with `omlx` arguments:

    /opt/homebrew/Cellar/omlx/0.8.5/libexec/bin/python3.11 scripts/omlx_launch.py serve --port 8916 ...
"""
import sys

import fastapi.telemetry._api as api

api._DEFERRED_PROVIDERS = api._DEFERRED_PROVIDERS | {("opentelemetry.logs._internal", "ProxyLoggerProvider")}

from omlx.cli import main  # noqa: E402

sys.exit(main())
