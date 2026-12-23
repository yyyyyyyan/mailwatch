import subprocess
from pathlib import Path

from mailwatch.notification.context import Context
from mailwatch.notification.exceptions import CommandNotFoundError


class NotificationHandler:
    CLICK_ACTION = "default"

    def __init__(
        self,
        cmd_fmt,
        summary_fmt,
        body_fmt,
        urgency,
        duration,
        icon_fmt,
        click_cmd_fmt=(),
    ):
        self.cmd_fmt = cmd_fmt
        self.summary_fmt = summary_fmt
        self.body_fmt = body_fmt
        self.urgency = urgency
        self.duration = duration
        self.icon_fmt = str(icon_fmt)
        self.click_cmd_fmt = click_cmd_fmt
        self._default_context = Context()

    @property
    def default_context(self):
        return self._default_context

    def set_default_context(self, **context):
        self._default_context = Context(**context)

    def add_default_context(self, **context):
        self._default_context.update(context)

    def get_cmd(self, **context):
        context = self.default_context | context
        cmd = [
            *self.cmd_fmt.format(**context).split(),
            f"--urgency={self.urgency}",
            f"--expire-time={self.duration}",
        ]
        if self.icon_fmt is not None:
            icon = Path(self.icon_fmt.format(**context)).resolve()
            if not icon.is_file():
                raise FileNotFoundError(f"'{icon}' is not a valid file")
            cmd.append(f"--icon={icon}")
        if self.click_cmd_fmt:
            cmd.append(f"--action={self.CLICK_ACTION}=Open")
        cmd.extend(
            [
                self.summary_fmt.format(**context),
                self.body_fmt.format(**context),
            ]
        )
        return cmd

    def get_click_cmd(self, **context):
        """Fill in each argument separately, so that a value from a message stays one argument."""
        context = self.default_context | context
        return [argument.format(**context) for argument in self.click_cmd_fmt]

    def send_notification(self, *cmd, **context):
        """Return whether the notification was clicked, which is only known once it closes."""
        if not cmd:
            cmd = self.get_cmd(**context)
        try:
            result = subprocess.run(cmd, capture_output=True, check=True)
        except FileNotFoundError as err:
            raise CommandNotFoundError(
                f"Notification command '{cmd[0]}' not found"
            ) from err
        return self.CLICK_ACTION in result.stdout.decode("utf8").splitlines()

    def run_click_command(self, *cmd):
        """Run the command in its own session and return its exit status once it ends."""
        try:
            return subprocess.run(
                cmd, stdin=subprocess.DEVNULL, start_new_session=True, check=False
            ).returncode
        except FileNotFoundError as err:
            raise CommandNotFoundError(f"Click command '{cmd[0]}' not found") from err
