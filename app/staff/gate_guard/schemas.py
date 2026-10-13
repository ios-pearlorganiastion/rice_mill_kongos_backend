from app.staff.base_schemas import (
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class GateGuardOtpLoginRequest(StaffOtpLoginRequest):
    pass


class GateGuardSendOtpRequest(StaffSendOtpRequest):
    pass


class GateGuardStatusRequest(StaffStatusRequest):
    pass


class GateGuardProfileOut(StaffProfileOut):
    pass


class GateGuardTokenResponse(StaffTokenBase):
    profile: GateGuardProfileOut
