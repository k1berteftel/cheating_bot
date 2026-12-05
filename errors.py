

class ApiRequestError(Exception):
    TEXT = 'ApiRequestError to SexySMM: {err}'


class RetryableOrderError(ApiRequestError):
    pass


class UncertainOrderError(ApiRequestError):
    pass
