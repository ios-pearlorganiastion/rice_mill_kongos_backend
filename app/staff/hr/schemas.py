from app.staff.base_schemas import (
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class HROtpLoginRequest(StaffOtpLoginRequest):
    pass


class HRSendOtpRequest(StaffSendOtpRequest):
    pass


class HRStatusRequest(StaffStatusRequest):
    pass


class HRProfileOut(StaffProfileOut):
    pass


class HRTokenResponse(StaffTokenBase):
    profile: HRProfileOut
