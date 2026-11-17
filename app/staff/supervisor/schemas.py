from app.staff.base_schemas import (
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class SupervisorOtpLoginRequest(StaffOtpLoginRequest):
    pass


class SupervisorSendOtpRequest(StaffSendOtpRequest):
    pass


class SupervisorStatusRequest(StaffStatusRequest):
    pass


class SupervisorProfileOut(StaffProfileOut):
    pass


class SupervisorTokenResponse(StaffTokenBase):
    profile: SupervisorProfileOut
