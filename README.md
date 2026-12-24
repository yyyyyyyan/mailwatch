# mailwatch
Script to send notification via notify-send on new maildir mail

## Opening the mail program from a notification
`--click-command` runs a command when the notification is clicked. It accepts the same `{placeholders}` as the summary and the body:

```bash
python3 -m mailwatch --default-notification-icon --notification-command /usr/bin/dunstify --click-command "systemd-run --user --collect kitty -e neomutt" <account>
```

- `systemd-run --user --collect` matters when mailwatch is itself a systemd service: the terminal stays open when the service restarts, and it gets the display that `systemctl --user show-environment` lists, which a service started before the desktop does not have.
- The notification daemon decides which mouse button counts as a click. In dunst it is the one set to `do_action`, the middle button by default.
- Values from a message, such as `{message.headers.from}`, are written by the sender. Each stays a single argument, but one that starts with `-` can be read as an option: put `--` before it or write `--option={placeholder}`, and never use it inside `sh -c`.
- The notification command must support `--action` and wait for the answer, like `notify-send` 0.8 and `dunstify` 1.13. Prefer `dunstify` with dunst: `notify-send` stops listening when `--notification-duration` runs out, so a click on a notification that dunst held back, for example while paused, does nothing.

## Running the tests
```bash
python3 -m unittest
```


[Email icon created by Freepik - Flaticon](https://www.flaticon.com/free-icons/email")
