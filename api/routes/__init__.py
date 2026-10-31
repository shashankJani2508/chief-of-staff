"""Every HTTP router, in one list. One module per feature so features never edit each other's files."""

from api.routes import actions, agent, auth, command, courses, cron, find, items, push, revise, settings, today

ROUTERS = [
    auth.router,
    items.router,
    settings.router,
    push.router,
    command.router,
    find.router,
    agent.router,
    today.router,
    revise.router,
    actions.router,
    cron.router,
    courses.router,
]
