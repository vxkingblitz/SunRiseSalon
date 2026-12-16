"""Apply the employee migration chain to the new lab database."""

from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory

from alembic import command
from alembic.config import Config

source = Path("/app/migrations")
with TemporaryDirectory(prefix="employee-migrations-") as directory:
    selected = Path(directory)
    (selected / "versions").mkdir()
    copy2(source / "env.py", selected)
    for migration in ("0001_bootstrap.py", "0002_employees.py"):
        copy2(source / "versions" / migration, selected / "versions")
    config = Config("/app/alembic.ini")
    config.set_main_option("script_location", str(selected))
    command.upgrade(config, "head")
