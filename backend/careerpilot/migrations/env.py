"""Alembic environment. The app passes its own connection; there is no offline mode."""

from typing import Any, Literal

from alembic import context

from careerpilot.models import Base, UTCDateTime


def render_item(type_: str, obj: Any, _autogen: Any) -> str | Literal[False]:
    """Keep migrations independent of app code, which can change later."""
    return "sa.DateTime()" if type_ == "type" and isinstance(obj, UTCDateTime) else False


connection = context.config.attributes["connection"]
context.configure(
    connection=connection,
    target_metadata=Base.metadata,
    render_as_batch=True,
    render_item=render_item,
)
with context.begin_transaction():
    context.run_migrations()
