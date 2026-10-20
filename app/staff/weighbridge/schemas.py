from app.staff.base_schemas import (
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class WeighbridgeOtpLoginRequest(StaffOtpLoginRequest):
    pass


class WeighbridgeVerifyOtpRequest(StaffOtpLoginRequest):
    pass


class WeighbridgeSendOtpRequest(StaffSendOtpRequest):
    pass


class WeighbridgeStatusRequest(StaffStatusRequest):
    pass


class WeighbridgeProfileOut(StaffProfileOut):
    pass


class WeighbridgeTokenResponse(StaffTokenBase):
    profile: WeighbridgeProfileOut
