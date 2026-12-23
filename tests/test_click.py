import logging
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from email.message import EmailMessage
from mailbox import Maildir
from pathlib import Path

from mailwatch.events import NewMailEventHandler

ROOT = Path(__file__).parent.parent
ICON = ROOT / "static/mail.png"
TIMEOUT = 10

NOTIFIER = """#!/bin/sh
printf '%s\\n' "$@" "--end--" >> "{folder}/shown"
while [ -e "{folder}/keep-open" ]; do sleep 0.05; done
cat "{folder}/answer"
exit "$(cat "{folder}/status")"
"""
MAIL_PROGRAM = """#!/bin/sh
printf '%s\\n' "$@" > "{folder}/opened.$$"
mv "{folder}/opened.$$" "{folder}/opened"
"""


def wait_until(condition):
    deadline = time.monotonic() + TIMEOUT
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError(f"Nothing happened within {TIMEOUT} seconds")
        time.sleep(0.02)


def wait_for_threads():
    for thread in threading.enumerate():
        if thread is not threading.current_thread():
            thread.join(TIMEOUT)


class ClickTestCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.notifier = self.write_script("notifier", NOTIFIER)
        self.mail_program = self.write_script("mail-program", MAIL_PROGRAM)
        self.answer("default")
        self.exit_status(0)
        (self.folder / "mail/account").mkdir(parents=True)
        self.inbox = Maildir(self.folder / "mail/account/INBOX")
        self.opened = self.folder / "opened"
        self.addCleanup(wait_for_threads)
        self.addCleanup(self.close_notifications)

    def write_script(self, name, content):
        script = self.folder / name
        script.write_text(content.format(folder=self.folder))
        script.chmod(0o700)
        return script

    def answer(self, action):
        (self.folder / "answer").write_text(f"{action}\n")

    def exit_status(self, status):
        (self.folder / "status").write_text(str(status))

    def keep_notifications_open(self):
        (self.folder / "keep-open").touch()

    def close_notifications(self):
        (self.folder / "keep-open").unlink(missing_ok=True)

    def shown(self):
        path = self.folder / "shown"
        return path.read_text().split("--end--\n")[:-1] if path.exists() else []

    def deliver(self, sender="Ana <ana@example.com>"):
        message = EmailMessage()
        message["From"] = sender
        message.set_content("Hello")
        key = self.inbox.add(message)
        return next(Path(self.inbox._path, "new").glob(f"{key}*"))

    def handler(self, *click_command):
        return NewMailEventHandler(
            [".*"],
            [],
            logging.getLogger("mailwatch.tests"),
            str(self.notifier),
            "New mail",
            "In {mailbox.name}",
            "normal",
            10000,
            ICON,
            click_command,
        )


class ClickCommandTest(ClickTestCase):
    def test_click_runs_the_command_with_context(self):
        handler = self.handler(str(self.mail_program), "-f", "{mailbox.path}")
        handler._on_new_mail(self.deliver())
        wait_until(self.opened.exists)
        self.assertEqual(
            self.opened.read_text().splitlines(), ["-f", str(self.inbox._path)]
        )

    def test_notification_offers_the_default_action(self):
        self.handler(str(self.mail_program))._on_new_mail(self.deliver())
        wait_until(self.shown)
        self.assertIn("--action=default=Open", self.shown()[0].splitlines())

    def test_ignored_notification_does_not_run_the_command(self):
        self.answer("")
        self.handler(str(self.mail_program))._on_new_mail(self.deliver())
        wait_for_threads()
        self.assertEqual(len(self.shown()), 1)
        self.assertFalse(self.opened.exists())

    def test_second_notification_arrives_while_the_first_is_open(self):
        self.keep_notifications_open()
        handler = self.handler(str(self.mail_program))
        messages = [
            self.deliver("Ana <ana@example.com>"),
            self.deliver("Rui <r@e.com>"),
        ]
        watcher = threading.Thread(
            target=lambda: [handler._on_new_mail(message) for message in messages]
        )
        watcher.start()
        wait_until(lambda: len(self.shown()) == len(messages))
        self.assertFalse(self.opened.exists())

    def test_watcher_is_free_while_the_mail_program_runs(self):
        handler = self.handler("/usr/bin/sleep", "1")
        started = time.monotonic()
        handler._on_new_mail(self.deliver())
        self.assertLess(time.monotonic() - started, 1)

    def test_sender_cannot_add_arguments(self):
        handler = self.handler(str(self.mail_program), "{message.headers.from}")
        handler._on_new_mail(self.deliver("Ana -e evil <ana@example.com>"))
        wait_until(self.opened.exists)
        self.assertEqual(
            self.opened.read_text().splitlines(), ["Ana -e evil <ana@example.com>"]
        )

    def test_missing_mail_program_is_logged(self):
        with self.assertLogs("mailwatch.tests", logging.ERROR) as logs:
            self.handler("/nowhere/mail")._on_new_mail(self.deliver())
            wait_for_threads()
        self.assertIn("Click command '/nowhere/mail' not found", logs.output[0])

    def test_failing_mail_program_is_logged(self):
        with self.assertLogs("mailwatch.tests", logging.ERROR) as logs:
            self.handler("/usr/bin/false")._on_new_mail(self.deliver())
            wait_for_threads()
        self.assertIn("Click command", logs.output[0])
        self.assertIn("status 1", logs.output[0])

    def test_failing_notifier_is_logged_and_runs_nothing(self):
        self.exit_status(3)
        with self.assertLogs("mailwatch.tests", logging.ERROR) as logs:
            self.handler(str(self.mail_program))._on_new_mail(self.deliver())
            wait_for_threads()
        self.assertIn("status 3", logs.output[0])
        self.assertFalse(self.opened.exists())

    def test_without_the_option_the_notification_has_no_action(self):
        self.handler()._on_new_mail(self.deliver())
        self.assertEqual(
            self.shown()[0].splitlines(),
            [
                "--urgency=normal",
                "--expire-time=10000",
                f"--icon={ICON}",
                "New mail",
                "In INBOX",
            ],
        )
        self.assertFalse(self.opened.exists())


class CommandLineTest(ClickTestCase):
    def test_click_command_option(self):
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "mailwatch",
                f"--mail-path={self.folder / 'mail'}",
                f"--notification-command={self.notifier}",
                f"--click-command={self.mail_program} -f '{{mailbox.name}} folder'",
                "--default-notification-icon",
                "account",
            ],
            cwd=ROOT,
            stderr=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(process.communicate)
        self.addCleanup(process.kill)
        for line in process.stderr:
            if "Watching for new files" in line:
                break
        self.deliver()
        wait_until(self.opened.exists)
        self.assertEqual(self.opened.read_text().splitlines(), ["-f", "INBOX folder"])
