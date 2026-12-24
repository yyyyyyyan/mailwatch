class IconNotFoundError(FileNotFoundError):
    pass


class CommandNotFoundError(FileNotFoundError):
    pass


class ClickCommandFormatError(ValueError):
    pass
