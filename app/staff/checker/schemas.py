from app.staff.base_schemas import (
    StaffLoginRequest,
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class CheckerLoginRequest(StaffLoginRequest):
    pass


class CheckerSendOtpRequest(StaffSendOtpRequest):
    pass


class CheckerOtpLoginRequest(StaffOtpLoginRequest):
    pass


class CheckerStatusRequest(StaffStatusRequest):
    pass


class CheckerProfileOut(StaffProfileOut):
    pass  # Extra Checker output fields go here


class CheckerTokenResponse(StaffTokenBase):
    profile: CheckerProfileOut