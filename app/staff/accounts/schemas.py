from app.staff.base_schemas import (
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class AccountsOtpLoginRequest(StaffOtpLoginRequest):
    pass


class AccountsVerifyOtpRequest(StaffOtpLoginRequest):
    pass


class AccountsSendOtpRequest(StaffSendOtpRequest):
    pass


class AccountsStatusRequest(StaffStatusRequest):
    pass


class AccountsProfileOut(StaffProfileOut):
    pass


class AccountsTokenResponse(StaffTokenBase):
    profile: AccountsProfileOut
