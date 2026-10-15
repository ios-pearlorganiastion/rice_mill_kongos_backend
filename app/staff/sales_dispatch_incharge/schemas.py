from app.staff.base_schemas import (
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class SalesDispatchInchargeOtpLoginRequest(StaffOtpLoginRequest):
    pass


class SalesDispatchInchargeVerifyOtpRequest(StaffOtpLoginRequest):
    pass


class SalesDispatchInchargeSendOtpRequest(StaffSendOtpRequest):
    pass


class SalesDispatchInchargeStatusRequest(StaffStatusRequest):
    pass


class SalesDispatchInchargeProfileOut(StaffProfileOut):
    pass


class SalesDispatchInchargeTokenResponse(StaffTokenBase):
    profile: SalesDispatchInchargeProfileOut
