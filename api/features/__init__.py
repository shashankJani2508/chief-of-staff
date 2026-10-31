"""Importing this package registers every command handler, scheduled job and startup hook."""

import api.actions.handlers  # noqa: F401
import api.find.handlers  # noqa: F401
import api.remind.handlers  # noqa: F401
import api.revise.handlers  # noqa: F401
import api.sources.nexus_content  # noqa: F401
import api.sources.nexus_courses  # noqa: F401
