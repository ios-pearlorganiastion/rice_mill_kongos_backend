from app.staff.base_schemas import (
    StaffLoginRequest,
    StaffProfileOut,
    StaffStatusRequest,
    StaffTokenBase,
)


class CheckerLoginRequest(StaffLoginRequest):
    pass


class CheckerStatusRequest(StaffStatusRequest):
    pass


class CheckerProfileOut(StaffProfileOut):
    pass  # Checker ke extra output fields yahan


class CheckerTokenResponse(StaffTokenBase):
    profile: CheckerProfileOut