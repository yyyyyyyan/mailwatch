from pathlib import Path
from subprocess import CalledProcessError
from threading import Thread

from watchdog.events import RegexMatchingEventHandler

from mailwatch.mailbox import MailWatchMailbox
from mailwatch.notification import NotificationHandler
from mailwatch.notification.exceptions import ClickCommandFormatError
from mailwatch.notification.exceptions import CommandNotFoundError
from mailwatch.notification.exceptions import IconNotFoundError


class NewMailEventHandler(RegexMatchingEventHandler):
    def __init__(
        self,
        regexes,
        ignore_regexes,
        logger,
        *notification_options,
    ):
        super().__init__(regexes, ignore_regexes, ignore_directories=True)
        self.logger = logger
        self.notification_handler = NotificationHandler(*notification_options)
        self.mailboxes = {}

    def _get_click_cmd(self, **context):
        try:
            return self.notification_handler.get_click_cmd(**context)
        except ClickCommandFormatError as err:
            self.logger.error("%s - the notification will not be clickable", err)
            return []

    def _send_notification(self, **context):
        click_cmd = self._get_click_cmd(**context)
        try:
            if click_cmd:
                cmd = self.notification_handler.get_clickable_cmd(**context)
            else:
                cmd = self.notification_handler.get_cmd(**context)
        except KeyError as err:
            self.logger.error("Key not found in context: '%s'", err)
        except IconNotFoundError as err:
            self.logger.error("%s - no icon will be used", err)
            self.notification_handler.icon_fmt = None
            self._send_notification(**context)
        else:
            if self.notification_handler.click_cmd_fmt:
                Thread(
                    target=self._run_commands, args=(cmd, click_cmd), daemon=True
                ).start()
            else:
                self._run_commands(cmd)

    def _run_commands(self, cmd, click_cmd=None):
        try:
            self.logger.debug("Running command: '%s'", cmd)
            clicked = self.notification_handler.send_notification(*cmd)
            if clicked and click_cmd:
                self.logger.debug("Running click command: '%s'", click_cmd)
                status = self.notification_handler.run_click_command(*click_cmd)
                if status:
                    self.logger.error("Click command exited with status %s", status)
        except CommandNotFoundError as err:
            self.logger.error(err)
        except CalledProcessError as err:
            self.logger.error(
                "Notification command returned an error and exited with status %(return_code)s: %(stderr)s",
                {"return_code": err.returncode, "stderr": err.stderr.decode("utf8")},
            )

    def _on_new_mail(self, message_path):
        message_path = Path(message_path)
        mailbox_path = message_path.parent.parent
        mailbox_name = mailbox_path.name
        if mailbox_name not in self.mailboxes:
            self.mailboxes[mailbox_name] = MailWatchMailbox(mailbox_path, create=False)
        mailbox = self.mailboxes[mailbox_name]
        context = {
            "mailbox": mailbox.get_context(),
            "message": mailbox.get_message_context(message_path.name),
        }
        self.logger.debug("Extra context for notification: %s", context)
        self._send_notification(**context)

    def on_created(self, event):
        self.logger.info("New file: '%s'", event.src_path)
        self._on_new_mail(event.src_path)

    def on_moved(self, event):
        self.logger.info("Moved file: '%s' -> '%s'", event.src_path, event.dest_path)
        self._on_new_mail(event.dest_path)
