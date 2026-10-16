from app.staff.base_schemas import (
    StaffOtpLoginRequest,
    StaffProfileOut,
    StaffSendOtpRequest,
    StaffStatusRequest,
    StaffTokenBase,
)


class PackagingOtpLoginRequest(StaffOtpLoginRequest):
    pass


class PackagingVerifyOtpRequest(StaffOtpLoginRequest):
    pass


class PackagingSendOtpRequest(StaffSendOtpRequest):
    pass


class PackagingStatusRequest(StaffStatusRequest):
    pass


class PackagingProfileOut(StaffProfileOut):
    pass


class PackagingTokenResponse(StaffTokenBase):
    profile: PackagingProfileOut
