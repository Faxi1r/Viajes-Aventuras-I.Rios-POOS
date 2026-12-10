"""Authentication and current-user session management."""
import logging
from dataclasses import replace
from typing import Optional, Type, TypeVar

from .. import config, messages as m
from ..models import Admin, Client, Role, User
from ..exceptions import (AccountLockedError, AppError, AuthenticationError, BusinessRuleError,
                          IntegrityViolation, NotFoundError, PermissionDeniedError, ValidationError)
from ..data.database import Database
from ..repositories import UserRepository
from .. import security as passwords
from .. import validators

log = logging.getLogger("travel_adventure.security")

class Session:
    """Stores the current user; services check login and role through this class."""
    def __init__(self) -> None:
        self._user: Optional[User] = None

    @property
    def user(self) -> Optional[User]:
        return self._user

    def start(self, user: User) -> None:
        self._user = user

    def end(self) -> None:
        self._user = None

    def require_login(self) -> User:
        if self._user is None:
            raise PermissionDeniedError(m.LOGIN_REQUIRED)
        return self._user

    def require_role(self, role: Role) -> User:
        user = self.require_login()
        if user.role != role:
            log.warning("Access denied: user_id=%s role=%s needed=%s",
                        user.user_id, user.role.value, role.value)
            raise PermissionDeniedError(m.ACCESS_DENIED)
        return user


U = TypeVar("U", bound=User)


class AuthService:
    def __init__(self, db: Database, users: UserRepository, session: Session):
        self.db, self.users, self.session = db, users, session

    # ---- hashing (class diagram: hash_password) ----
    @staticmethod
    def hash_password(password: str) -> str:
        return passwords.hash_password(password)

    # ---- UC-01: sign up ----
    def register_user(self, name: object, email: object, password: object) -> Client:
        return self._create(Client, name, email, password, config.PASSWORD_MIN)

    def create_admin(self, name: object, email: object, password: object) -> Admin:
        """Not in the menu on purpose. Used only by scripts/create_admin.py."""
        return self._create(Admin, name, email, password, config.PASSWORD_MIN_ADMIN)

    def admin_exists(self) -> bool:
        with self.db.transaction() as conn:
            return self.users.admin_exists(conn)

    def email_exists(self, email: object) -> bool:
        """Check an address before asking for a password in the registration form.

        The UNIQUE constraint and the check inside _create remain the final guard
        against two registrations arriving at the same time.
        """
        clean_mail = validators.clean_email(email)
        with self.db.transaction() as conn:
            return self.users.email_exists(conn, clean_mail)

    def _create(self, cls: Type[U], name: object, email: object, password: object,
                min_password: int) -> U:
        clean_name, clean_mail = validators.validate_registration(
            name, email, password, min_password)
        if not isinstance(password, str):         # already guaranteed above; explicit, not `assert`
            raise ValidationError(m.PASSWORD_WEAK.format(
                min=min_password, max=config.PASSWORD_MAX_BYTES))
        user = cls(name=clean_name, email=clean_mail, password_hash=self.hash_password(password))
        validators.validate_user(user)
        try:
            with self.db.transaction() as conn:
                if self.users.email_exists(conn, clean_mail):
                    raise BusinessRuleError(m.EMAIL_TAKEN)
                user.user_id = self.users.add(conn, user)
        except IntegrityViolation:                 # two sign-ups at the same time
            raise BusinessRuleError(m.EMAIL_TAKEN) from None
        log.info("User created: user_id=%s role=%s", user.user_id, user.role.value)
        return user

    # ---- UC-02: log in ----
    def login(self, email: object, password: object) -> User:
        secret = password if isinstance(password, str) else ""
        try:
            clean_mail = validators.clean_email(email)
        except AppError:
            passwords.verify_password(secret, passwords.dummy_hash())   # same timing
            raise AuthenticationError(m.BAD_CREDENTIALS) from None

        failure: Optional[AppError] = None   # filled inside the transaction, raised after commit
        user: Optional[User] = None
        with self.db.transaction() as conn:
            found = self.users.get_by_email(conn, clean_mail)
            if found is None:
                passwords.verify_password(secret, passwords.dummy_hash())
                failure = AuthenticationError(m.BAD_CREDENTIALS)
            elif found.is_locked:
                log.warning("Login on locked account: user_id=%s", found.user_id)
                failure = AccountLockedError(m.ACCOUNT_LOCKED)
            elif passwords.verify_password(secret, found.password_hash):
                if found.failed_attempts:
                    self.users.save_login_state(conn, found.uid, 0, False)
                user = found
            else:
                attempts = found.failed_attempts + 1
                locked = attempts >= config.MAX_FAILED_ATTEMPTS
                self.users.save_login_state(conn, found.uid, attempts, locked)
                log.warning("Failed login: user_id=%s attempts=%s locked=%s",
                            found.user_id, attempts, locked)
                failure = AccountLockedError(m.ACCOUNT_LOCKED) if locked \
                    else AuthenticationError(m.BAD_CREDENTIALS)
        if failure is not None:
            raise failure
        if user is None:                                  # unreachable; keeps the types honest
            raise AuthenticationError(m.BAD_CREDENTIALS)
        self.session.start(replace(user, password_hash=""))   # the hash is not kept in memory
        log.info("Login ok: user_id=%s", user.user_id)
        return user

    def logout(self) -> None:
        self.session.end()

    # ---- operator tool (NOT in the menu): scripts/unlock_user.py ----
    def unlock_account(self, email: object) -> None:
        """Reset the lock. No role check on purpose: only someone with access to
        the machine can run the script. Never call this from a menu."""
        clean_mail = validators.clean_email(email)
        with self.db.transaction() as conn:
            user = self.users.get_by_email(conn, clean_mail)
            if user is None:
                raise NotFoundError(m.USER_NOT_FOUND)
            self.users.save_login_state(conn, user.uid, 0, False)
        log.warning("Account unlocked by operator: user_id=%s", user.user_id)
