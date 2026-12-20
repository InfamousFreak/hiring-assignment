"""Order issues by how many people they are hurting now.

"Now" is the latest file. A person whose app crashed counts as one; a person
who only met an error the app caught counts as a quarter.
"""

CAUGHT_WEIGHT = 0.25


def harm(users: int, crashed_users: int) -> float:
    """People hurt in the latest file, weighted by how badly."""
    return crashed_users + CAUGHT_WEIGHT * (users - crashed_users)
