"""Typed errors mapped to CLI exit codes and HTTP statuses (specs/06-testing.md, contracts API)."""


class EnergyTwinError(Exception):
    code = "unexpected"
    exit_code = 1
    http_status = 500

    def __init__(self, message: str, details: dict | None = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


class InvalidInputError(EnergyTwinError):
    code, exit_code, http_status = "invalid_input", 2, 400


class MissingArtifactError(EnergyTwinError):
    """Unknown run/model or missing artifact."""

    code, exit_code, http_status = "not_found", 3, 404


class IncompatibleModelError(MissingArtifactError):
    code = "incompatible_model"


class InvariantError(EnergyTwinError):
    code, exit_code, http_status = "invariant_failed", 4, 500


class StaleTickError(EnergyTwinError):
    code, exit_code, http_status = "stale_tick", 2, 409
