from app.staff.base_schemas import (
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class GodownInchargeOtpLoginRequest(StaffOtpLoginRequest):
    pass


class GodownInchargeSendOtpRequest(StaffSendOtpRequest):
    pass


class GodownInchargeStatusRequest(StaffStatusRequest):
    pass


class GodownInchargeProfileOut(StaffProfileOut):
    pass


class GodownInchargeTokenResponse(StaffTokenBase):
    profile: GodownInchargeProfileOut
