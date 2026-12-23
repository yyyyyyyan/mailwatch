# mailwatch
Script to send notification via notify-send on new maildir mail

## Opening the mail program from a notification
`--click-command` runs a command when the notification is clicked. It accepts the same `{placeholders}` as the summary and the body:

```bash
python3 -m mailwatch --default-notification-icon --click-command "systemd-run --user --collect kitty -e neomutt" <account>
```

- `systemd-run --user --collect` matters when mailwatch is itself a systemd service: the terminal gets the current display, and it stays open when the service restarts.
- The notification daemon decides which mouse button counts as a click. In dunst it is the one set to `do_action`, the middle button by default.
- The notification command must support `--action` and wait for the answer, like `notify-send` 0.8.

## Running the tests
```bash
python3 -m unittest
```


[Email icon created by Freepik - Flaticon](https://www.flaticon.com/free-icons/email")
