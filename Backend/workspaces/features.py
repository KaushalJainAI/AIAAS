"""The code feature flow: plan, approve, build, pull request (shapes only so far)."""
from __future__ import annotations


class FeatureError(Exception):
    def __init__(self, message: str, status: int = 409, detail: str = ''):
        super().__init__(message)
        self.status = status
        self.detail = detail


def find(user, pk: int):
    raise NotImplementedError


def listing(user, project_id: int | None) -> dict:
    raise NotImplementedError


async def create(user, project_id: int, title: str, intent: str):
    """Ask for a feature; starts the planning run."""
    raise NotImplementedError


async def detail(pk: int) -> dict:
    raise NotImplementedError


async def diff(feature) -> dict:
    raise NotImplementedError


async def approve_plan(feature, commands: dict | None) -> None:
    """Approve the plan and start the build."""
    raise NotImplementedError


async def replan(feature, note: str) -> None:
    """Ask for a new plan."""
    raise NotImplementedError


async def open_pull_request(feature) -> None:
    """Commit, push and open the pull request."""
    raise NotImplementedError


async def cancel(feature) -> None:
    """Stop the feature, keeping its branch and files."""
    raise NotImplementedError


async def retry(feature) -> None:
    """Repeat the step that failed."""
    raise NotImplementedError
