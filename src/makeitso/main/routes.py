from itertools import groupby

import sqlalchemy as sa
from flask import Blueprint, render_template, request, session

from makeitso.deploys.queries import current_deploy, last_successful_deploy, previous_deploys
from makeitso.extensions import db
from makeitso.models.stack import Stack

# A blueprint groups related routes; create_app() registers it on the app.
bp = Blueprint("main", __name__)

# Pipeline order for the stack list; names on the same line share a rank
ENVIRONMENT_ORDER = [
    ["local"],
    ["dev", "development"],
    ["test", "testing", "qa", "uat"],
    ["staging"],
    ["prod", "production"],
]


def _environment_rank() -> sa.Case:
    """Sorts known environments in pipeline order, any other name after them"""
    ranks = {name: rank for rank, names in enumerate(ENVIRONMENT_ORDER) for name in names}
    return sa.case(ranks, value=sa.func.lower(Stack.environment), else_=len(ENVIRONMENT_ORDER))


@bp.get("/healthz")
def healthz():
    return {"status": "ok"}


# Public so logging out lands here instead of bouncing straight back through GitHub login
@bp.get("/")
def index():
    # Logged-out users only see the login button, so skip the queries
    if not session.get("user"):
        return render_template("main/index.html")

    query = request.args.get("q", "").strip()
    select = Stack.active()
    if query:
        # Matches "org", "repo", "org/repo", branch or environment, ignoring case
        select = select.where(
            sa.or_(
                sa.func.concat(Stack.organization, "/", Stack.repository).icontains(
                    query, autoescape=True
                ),
                Stack.branch.icontains(query, autoescape=True),
                Stack.environment.icontains(query, autoescape=True),
            )
        )
    stacks = db.session.scalars(
        select.order_by(
            Stack.organization, Stack.repository, _environment_rank(), Stack.environment
        )
    ).all()
    # One group per repo, in the order above
    groups = [
        (f"{org}/{repo}", list(group))
        for (org, repo), group in groupby(stacks, key=lambda s: (s.organization, s.repository))
    ]
    # Each stack's state for the list: a running deploy, the latest finished one, and what's live
    states = {
        stack.id: {
            "running": current_deploy(stack.id),
            "latest": next(iter(previous_deploys(stack.id, limit=1)), None),
            "live": last_successful_deploy(stack.id),
        }
        for stack in stacks
    }
    return render_template(
        "main/index.html", stacks=stacks, groups=groups, states=states, query=query
    )
