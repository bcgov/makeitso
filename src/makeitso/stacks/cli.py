# The command-line library Flask's `flask` command is built on
import os
from datetime import UTC, datetime

import click

from makeitso.extensions import db
from makeitso.models.stack import Stack
from makeitso.stacks.routes import bp
from makeitso.stacks.tasks import enqueue_stale_syncs

# Fake stacks for trying the stack list locally
DEMO_ORG = "demo-org"
DEMO_STACKS = {
    "example-api": ["dev", "test", "prod"],
    "example-web": ["dev", "test", "prod"],
    "example-docs": ["dev", "prod"],
    "example-worker": ["dev", "test", "prod"],
    "example-jobs": ["prod"],
}


@bp.cli.command("sync")
def sync_command() -> None:
    """Queue syncs for stacks that haven't synced in a while"""
    count = enqueue_stale_syncs()
    click.echo(f"Queued a sync for {count} stack(s)")


@bp.cli.command("seed")
def seed_command() -> None:
    """Add fake stacks to the local database"""
    if os.environ.get("MAKEITSO_ENV") != "local":
        raise click.ClickException("Only runs with MAKEITSO_ENV=local")

    existing = {
        (stack.repository, stack.environment)
        for stack in db.session.scalars(Stack.active().where(Stack.organization == DEMO_ORG))
    }
    added = 0
    for repository, environments in DEMO_STACKS.items():
        for environment in environments:
            if (repository, environment) in existing:
                continue
            # One locked stack, to see the lock icon in the list
            locked = (repository, environment) == ("example-api", "prod")
            db.session.add(
                Stack(
                    organization=DEMO_ORG,
                    repository=repository,
                    branch="main",
                    name=f"{repository}-{environment}",
                    environment=environment,
                    locked=locked,
                    lock_reason="Demo lock" if locked else None,
                    # Marked as synced so background syncs don't try GitHub right away
                    synced_at=datetime.now(UTC),
                )
            )
            added += 1
    db.session.commit()
    click.echo(f"Added {added} fake stack(s) under {DEMO_ORG}")
