class AppError(RuntimeError):
    """Base class for errors we can explain to the user in one sentence."""


class OllamaError(AppError):
    pass


class PlanError(AppError):
    pass


class FinderError(AppError):
    pass


class MacroError(AppError):
    pass
