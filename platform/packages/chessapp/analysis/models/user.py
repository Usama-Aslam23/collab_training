"""Re-export canonical User (shared schema on `users` table)."""

from chessapp.shared.models.user import User

__all__ = ["User"]
