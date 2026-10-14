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
    pass  # Extra Checker output fields go here


class CheckerTokenResponse(StaffTokenBase):
    profile: CheckerProfileOut