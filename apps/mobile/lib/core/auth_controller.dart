import 'dart:async';
import 'dart:convert';
import 'package:flutter/foundation.dart';

import 'api_client.dart';
import 'passkey_bridge.dart';
import 'secure_storage.dart';

class UserProfile {
  final String id;
  final String? email;
  final String? phone;
  final String? displayName;
  final String role;
  final String status;

  UserProfile({
    required this.id,
    this.email,
    this.phone,
    this.displayName,
    required this.role,
    required this.status,
  });

  factory UserProfile.fromJson(Map<String, dynamic> json) {
    return UserProfile(
      id: json['id'].toString(),
      email: json['email']?.toString(),
      phone: json['phone']?.toString(),
      displayName: json['display_name']?.toString(),
      role: (json['role'] ?? 'customer').toString(),
      status: (json['status'] ?? 'active').toString(),
    );
  }
}

class MfaChallengeState {
  final String challengeToken;
  final List<String> availableMethods;
  final int expiresIn;

  const MfaChallengeState({
    required this.challengeToken,
    required this.availableMethods,
    required this.expiresIn,
  });

  factory MfaChallengeState.fromJson(Map<String, dynamic> json) {
    final methods = (json['available_methods'] as List<dynamic>? ?? const [])
        .map((e) => e.toString())
        .toList();
    return MfaChallengeState(
      challengeToken: (json['mfa_challenge_token'] ?? '').toString(),
      availableMethods: methods,
      expiresIn: (json['expires_in'] as num?)?.toInt() ?? 300,
    );
  }
}

class AuthPostureClaims {
  final List<String> amr;
  final bool mfaVerified;
  final String mfaLevel;
  final bool mfaEnrollmentRequired;
  final int? authTime;

  const AuthPostureClaims({
    required this.amr,
    required this.mfaVerified,
    required this.mfaLevel,
    required this.mfaEnrollmentRequired,
    this.authTime,
  });

  factory AuthPostureClaims.empty() => const AuthPostureClaims(
        amr: <String>[],
        mfaVerified: false,
        mfaLevel: 'none',
        mfaEnrollmentRequired: false,
      );

  factory AuthPostureClaims.decodeFromJwt(String? token) {
    if (token == null || token.isEmpty) return AuthPostureClaims.empty();
    final parts = token.split('.');
    if (parts.length != 3) return AuthPostureClaims.empty();
    try {
      final normalized = base64Url.normalize(parts[1]);
      final payload = jsonDecode(utf8.decode(base64Url.decode(normalized)));
      if (payload is! Map<String, dynamic>) return AuthPostureClaims.empty();
      final amrList = (payload['amr'] as List<dynamic>? ?? const [])
          .map((e) => e.toString())
          .toList();
      return AuthPostureClaims(
        amr: amrList,
        mfaVerified: payload['mfa_verified'] == true,
        mfaLevel: (payload['mfa_level'] ?? 'none').toString(),
        mfaEnrollmentRequired: payload['mfa_enrollment_required'] == true,
        authTime: (payload['auth_time'] as num?)?.toInt(),
      );
    } catch (_) {
      return AuthPostureClaims.empty();
    }
  }
}

class PasskeySummary {
  final String id;
  final String credentialId;
  final String? deviceName;
  final List<String> transports;
  final int signCount;
  final bool backupEligible;
  final bool backupState;
  final String? lastUsedAt;
  final String? createdAt;

  const PasskeySummary({
    required this.id,
    required this.credentialId,
    this.deviceName,
    required this.transports,
    required this.signCount,
    required this.backupEligible,
    required this.backupState,
    this.lastUsedAt,
    this.createdAt,
  });

  factory PasskeySummary.fromJson(Map<String, dynamic> json) {
    return PasskeySummary(
      id: (json['id'] ?? '').toString(),
      credentialId: (json['credential_id'] ?? '').toString(),
      deviceName: json['device_name']?.toString(),
      transports: (json['transports'] as List<dynamic>? ?? const [])
          .map((e) => e.toString())
          .toList(),
      signCount: (json['sign_count'] as num?)?.toInt() ?? 0,
      backupEligible: json['backup_eligible'] == true,
      backupState: json['backup_state'] == true,
      lastUsedAt: json['last_used_at']?.toString(),
      createdAt: json['created_at']?.toString(),
    );
  }
}

class TotpStatus {
  final bool enabled;
  final String? verifiedAt;
  final String? createdAt;

  const TotpStatus({
    required this.enabled,
    this.verifiedAt,
    this.createdAt,
  });

  factory TotpStatus.fromJson(Map<String, dynamic> json) {
    return TotpStatus(
      enabled: json['enabled'] == true,
      verifiedAt: json['verified_at']?.toString(),
      createdAt: json['created_at']?.toString(),
    );
  }
}

class TotpEnrollmentStart {
  final String manualEntryKey;
  final String provisioningUri;
  final String issuer;
  final String accountName;

  const TotpEnrollmentStart({
    required this.manualEntryKey,
    required this.provisioningUri,
    required this.issuer,
    required this.accountName,
  });

  factory TotpEnrollmentStart.fromJson(Map<String, dynamic> json) {
    return TotpEnrollmentStart(
      manualEntryKey: (json['manual_entry_key'] ?? '').toString(),
      provisioningUri: (json['provisioning_uri'] ?? '').toString(),
      issuer: (json['issuer'] ?? 'ARTHA').toString(),
      accountName: (json['account_name'] ?? '').toString(),
    );
  }
}

class RecoveryCodesStatus {
  final int remainingCount;
  final String? batchId;
  final String? createdAt;

  const RecoveryCodesStatus({
    required this.remainingCount,
    this.batchId,
    this.createdAt,
  });

  factory RecoveryCodesStatus.fromJson(Map<String, dynamic> json) {
    return RecoveryCodesStatus(
      remainingCount: (json['remaining_count'] as num?)?.toInt() ?? 0,
      batchId: json['batch_id']?.toString(),
      createdAt: json['created_at']?.toString(),
    );
  }
}

class RecoveryCodesGenerated {
  final String batchId;
  final List<String> codes;
  final int count;

  const RecoveryCodesGenerated({
    required this.batchId,
    required this.codes,
    required this.count,
  });

  factory RecoveryCodesGenerated.fromJson(Map<String, dynamic> json) {
    return RecoveryCodesGenerated(
      batchId: (json['batch_id'] ?? '').toString(),
      codes: (json['codes'] as List<dynamic>? ?? const [])
          .map((e) => e.toString())
          .toList(),
      count: (json['count'] as num?)?.toInt() ?? 0,
    );
  }
}

String mapMobileAuthError(Object error) {
  if (error is PasskeyBridgeException) {
    return error.message;
  }
  if (error is ApiException) {
    switch (error.code) {
      case 'GOOGLE_OIDC_NOT_CONFIGURED':
        return 'Google sign-in is not configured on this server.';
      case 'INVALID_REDIRECT_URI':
        return 'Google sign-in redirect URI is not allowlisted.';
      case 'OIDC_BROWSER_BINDING_MISSING':
      case 'OIDC_STATE_INVALID':
        return 'Google sign-in session expired or did not match. Please try again.';
      case 'PROVIDER_NOT_CONFIGURED':
        return error.message.isNotEmpty
            ? error.message
            : 'OTP delivery provider is not configured.';
      case 'OTP_DELIVERY_FAILED':
        return 'Unable to deliver verification code right now.';
      case 'INVALID_OTP':
        return 'Incorrect verification code. Please check and try again.';
      case 'OTP_EXPIRED':
        return 'This verification code has expired. Please request a new one.';
      case 'OTP_MAX_ATTEMPTS':
        return 'Maximum attempts exceeded. Please request a new code.';
      case 'OTP_RESEND_COOLDOWN':
        return 'Please wait before requesting another code.';
      case 'RATE_LIMIT_EXCEEDED':
        return 'Too many attempts. Please try again shortly.';
      case 'RATE_LIMITER_UNAVAILABLE':
        return 'Authentication service is temporarily busy. Please try again.';
      case 'INVALID_CREDENTIALS':
        return 'Invalid email/phone or password.';
      case 'ACCOUNT_INACTIVE':
      case 'ACCOUNT_DISABLED':
        return 'This account is inactive or disabled.';
      case 'INVALID_EMAIL':
        return 'Enter a valid email address.';
      case 'INVALID_PHONE':
        return 'Enter a valid mobile number (e.g. +91 9876543210).';
      case 'WEBAUTHN_CHALLENGE_EXPIRED':
      case 'WEBAUTHN_CHALLENGE_CONSUMED':
        return 'Passkey challenge expired. Please try again.';
      case 'WEBAUTHN_USER_VERIFICATION_REQUIRED':
        return 'Biometric or device PIN verification is required for this passkey.';
      case 'WEBAUTHN_CREDENTIAL_NOT_FOUND':
        return 'This passkey is no longer registered on your account.';
      case 'WEBAUTHN_VERIFICATION_FAILED':
      case 'WEBAUTHN_SIGN_COUNT_INVALID':
        return 'Passkey verification failed. Use another sign-in method or recovery code.';
      case 'MFA_CHALLENGE_INVALID':
      case 'MFA_CHALLENGE_EXPIRED':
        return 'Your MFA verification challenge expired. Please sign in again.';
      case 'MFA_ENROLLMENT_REQUIRED':
        return 'MFA enrollment is required before accessing this workspace.';
      case 'INVALID_TOTP_CODE':
        return 'Invalid 6-digit authenticator code. Please try again.';
      case 'TOTP_CODE_REUSED':
        return 'This authenticator code was already used. Wait for the next 30-second code.';
      case 'TOTP_NOT_ENABLED':
        return 'Authenticator app MFA is not currently enabled.';
      case 'TOTP_ALREADY_ENABLED':
        return 'Authenticator app MFA is already enabled.';
      case 'INVALID_RECOVERY_CODE':
        return 'Invalid or already-used recovery code.';
      case 'RECOVERY_CODE_EXHAUSTED':
        return 'No remaining recovery codes. Contact an administrator.';
      case 'FRESH_AUTH_REQUIRED':
      case 'REAUTH_REQUIRED':
        return 'Recent authentication or password/TOTP reauthentication is required for this security action.';
      case 'LAST_MFA_FACTOR_PROTECTED':
        return 'Cannot remove your last active MFA factor while mandatory MFA is required.';
      default:
        return error.message.isNotEmpty ? error.message : 'Authentication failed.';
    }
  }
  return 'Unable to connect to ARTHA backend. Check your network and server URL.';
}

class AuthController extends ChangeNotifier {
  final ArthaApiClient api;
  final SecureTokenStore tokenStore;
  final PasskeyBridge passkeyBridge;

  UserProfile? _user;
  String? _accessToken;
  AuthPostureClaims _posture = AuthPostureClaims.empty();
  bool _sessionExpired = false;
  bool _restoringSession = false;
  String? _restoreError;
  Completer<String?>? _refreshCompleter;

  AuthController({
    required this.api,
    required this.tokenStore,
    PasskeyBridge? passkeyBridge,
  }) : passkeyBridge = passkeyBridge ?? NativePasskeyBridge() {
    api.onRefreshToken = refreshSession;
    api.onUnauthorized = handleUnauthorized;
  }

  UserProfile? get user => _user;
  String? get accessToken => _accessToken;
  AuthPostureClaims get posture => _posture;
  bool get isAuthenticated => _accessToken != null && _user != null;
  bool get sessionExpired => _sessionExpired;
  bool get isRestoringSession => _restoringSession;
  String? get restoreError => _restoreError;
  bool get isAnalystOrAdmin {
    final r = (_user?.role ?? '').toLowerCase();
    return r == 'analyst' || r == 'admin';
  }

  bool get mfaEnrollmentRequired => _posture.mfaEnrollmentRequired;
  bool get mfaVerified => _posture.mfaVerified;

  Future<void> _completeTokenSession(Map<String, dynamic> tokenResp) async {
    final access = tokenResp['access_token'].toString();
    final refresh = tokenResp['refresh_token'].toString();

    final profileJson = await api.request(
      '/users/me',
      token: access,
    ) as Map<String, dynamic>;

    await tokenStore.writeTokens(accessToken: access, refreshToken: refresh);
    _accessToken = access;
    _posture = AuthPostureClaims.decodeFromJwt(access);
    _user = UserProfile.fromJson(profileJson);
    _sessionExpired = false;
    notifyListeners();
  }

  Future<MfaChallengeState?> login(String identifier, String password) async {
    _sessionExpired = false;
    final resp = await api.request(
      '/auth/mobile/login',
      method: 'POST',
      body: {'identifier': identifier, 'password': password},
    ) as Map<String, dynamic>;
    if (resp['mfa_required'] == true) {
      return MfaChallengeState.fromJson(resp);
    }
    await _completeTokenSession(resp);
    return null;
  }

  Future<void> completeMfaChallenge({
    required String challengeToken,
    String? totpCode,
    String? recoveryCode,
  }) async {
    _sessionExpired = false;
    final body = <String, dynamic>{
      'mfa_challenge_token': challengeToken,
    };
    if (totpCode != null && totpCode.trim().isNotEmpty) {
      body['totp_code'] = totpCode.trim();
    }
    if (recoveryCode != null && recoveryCode.trim().isNotEmpty) {
      body['recovery_code'] = recoveryCode.trim();
    }
    final tokenResp = await api.request(
      '/auth/mobile/mfa/verify',
      method: 'POST',
      body: body,
    ) as Map<String, dynamic>;
    await _completeTokenSession(tokenResp);
  }

  Future<MfaChallengeState?> loginWithPasskey({String? identifier}) async {
    _sessionExpired = false;
    final reqBody = <String, dynamic>{};
    if (identifier != null && identifier.trim().isNotEmpty) {
      reqBody['identifier'] = identifier.trim();
    }
    final startResp = await api.request(
      '/auth/passkeys/authenticate/options',
      method: 'POST',
      body: reqBody,
    ) as Map<String, dynamic>;

    final challengeId = (startResp['challenge_id'] ?? '').toString();
    final options = (startResp['options'] as Map<String, dynamic>?) ??
        <String, dynamic>{};
    final assertion = await passkeyBridge.authenticate(options);

    final verifyResp = await api.request(
      '/auth/mobile/passkeys/authenticate/verify',
      method: 'POST',
      body: {
        'challenge_id': challengeId,
        'credential': assertion,
      },
    ) as Map<String, dynamic>;
    if (verifyResp['mfa_required'] == true) {
      return MfaChallengeState.fromJson(verifyResp);
    }
    await _completeTokenSession(verifyResp);
    return null;
  }

  Future<void> recoverWithCode({
    required String identifier,
    required String password,
    required String recoveryCode,
    bool revokeLostPasskeys = true,
  }) async {
    _sessionExpired = false;
    final tokenResp = await api.request(
      '/auth/mobile/recovery/verify-code',
      method: 'POST',
      body: {
        'identifier': identifier.trim(),
        'password': password,
        'recovery_code': recoveryCode.trim(),
        'revoke_lost_passkeys': revokeLostPasskeys,
      },
    ) as Map<String, dynamic>;
    await _completeTokenSession(tokenResp);
  }

  Future<List<PasskeySummary>> listPasskeys() async {
    final res = await api.request('/auth/passkeys', token: _accessToken);
    if (res is List) {
      return res
          .whereType<Map<String, dynamic>>()
          .map(PasskeySummary.fromJson)
          .toList();
    }
    return const <PasskeySummary>[];
  }

  Future<PasskeySummary> registerPasskey({String? deviceName}) async {
    final startResp = await api.request(
      '/auth/passkeys/register/options',
      method: 'POST',
      token: _accessToken,
      body: const <String, dynamic>{},
    ) as Map<String, dynamic>;
    final challengeId = (startResp['challenge_id'] ?? '').toString();
    final options = (startResp['options'] as Map<String, dynamic>?) ??
        <String, dynamic>{};
    final credential = await passkeyBridge.register(options);

    final verifyResp = await api.request(
      '/auth/passkeys/register/verify',
      method: 'POST',
      token: _accessToken,
      body: {
        'challenge_id': challengeId,
        'credential': credential,
        if (deviceName != null && deviceName.trim().isNotEmpty)
          'device_name': deviceName.trim(),
      },
    ) as Map<String, dynamic>;
    await _tryRefreshPostureIfNeeded();
    return PasskeySummary.fromJson(verifyResp);
  }

  Future<PasskeySummary> renamePasskey(
    String passkeyId,
    String deviceName,
  ) async {
    final resp = await api.request(
      '/auth/passkeys/$passkeyId',
      method: 'PATCH',
      token: _accessToken,
      body: {'device_name': deviceName.trim()},
    ) as Map<String, dynamic>;
    return PasskeySummary.fromJson(resp);
  }

  Future<void> revokePasskey(String passkeyId) async {
    await api.request(
      '/auth/passkeys/$passkeyId',
      method: 'DELETE',
      token: _accessToken,
    );
  }

  Future<TotpStatus> getTotpStatus() async {
    final resp = await api.request('/auth/totp/status', token: _accessToken)
        as Map<String, dynamic>;
    return TotpStatus.fromJson(resp);
  }

  Future<TotpEnrollmentStart> startTotpEnrollment() async {
    final resp = await api.request(
      '/auth/totp/enroll/start',
      method: 'POST',
      token: _accessToken,
    ) as Map<String, dynamic>;
    return TotpEnrollmentStart.fromJson(resp);
  }

  Future<TotpStatus> confirmTotpEnrollment(String code) async {
    final resp = await api.request(
      '/auth/totp/enroll/confirm',
      method: 'POST',
      token: _accessToken,
      body: {'code': code.trim()},
    ) as Map<String, dynamic>;
    await _tryRefreshPostureIfNeeded();
    return TotpStatus.fromJson(resp);
  }

  Future<TotpStatus> disableTotp({
    String? currentPassword,
    String? totpCode,
  }) async {
    final body = <String, dynamic>{};
    if (currentPassword != null && currentPassword.isNotEmpty) {
      body['current_password'] = currentPassword;
    }
    if (totpCode != null && totpCode.trim().isNotEmpty) {
      body['totp_code'] = totpCode.trim();
    }
    final resp = await api.request(
      '/auth/totp/disable',
      method: 'POST',
      token: _accessToken,
      body: body,
    ) as Map<String, dynamic>;
    return TotpStatus.fromJson(resp);
  }

  Future<TotpEnrollmentStart> resetTotp({
    String? currentPassword,
    String? totpCode,
  }) async {
    final body = <String, dynamic>{};
    if (currentPassword != null && currentPassword.isNotEmpty) {
      body['current_password'] = currentPassword;
    }
    if (totpCode != null && totpCode.trim().isNotEmpty) {
      body['totp_code'] = totpCode.trim();
    }
    final resp = await api.request(
      '/auth/totp/reset',
      method: 'POST',
      token: _accessToken,
      body: body,
    ) as Map<String, dynamic>;
    return TotpEnrollmentStart.fromJson(resp);
  }

  Future<RecoveryCodesStatus> getRecoveryCodesStatus() async {
    final resp = await api.request(
      '/auth/recovery/codes/status',
      token: _accessToken,
    ) as Map<String, dynamic>;
    return RecoveryCodesStatus.fromJson(resp);
  }

  Future<RecoveryCodesGenerated> generateRecoveryCodes({
    String? currentPassword,
    String? totpCode,
  }) async {
    final body = <String, dynamic>{};
    if (currentPassword != null && currentPassword.isNotEmpty) {
      body['current_password'] = currentPassword;
    }
    if (totpCode != null && totpCode.trim().isNotEmpty) {
      body['totp_code'] = totpCode.trim();
    }
    final resp = await api.request(
      '/auth/recovery/codes/generate',
      method: 'POST',
      token: _accessToken,
      body: body,
    ) as Map<String, dynamic>;
    return RecoveryCodesGenerated.fromJson(resp);
  }

  Future<RecoveryCodesGenerated> regenerateRecoveryCodes({
    String? currentPassword,
    String? totpCode,
  }) async {
    final body = <String, dynamic>{};
    if (currentPassword != null && currentPassword.isNotEmpty) {
      body['current_password'] = currentPassword;
    }
    if (totpCode != null && totpCode.trim().isNotEmpty) {
      body['totp_code'] = totpCode.trim();
    }
    final resp = await api.request(
      '/auth/recovery/codes/regenerate',
      method: 'POST',
      token: _accessToken,
      body: body,
    ) as Map<String, dynamic>;
    return RecoveryCodesGenerated.fromJson(resp);
  }

  Future<void> _tryRefreshPostureIfNeeded() async {
    if (!mfaEnrollmentRequired) return;
    try {
      final refresh = await tokenStore.readRefreshToken();
      if (refresh == null || refresh.isEmpty) return;
      final rotated = await api.request(
        '/auth/mobile/refresh',
        method: 'POST',
        body: {'refresh_token': refresh},
      ) as Map<String, dynamic>;
      final newAccess = rotated['access_token'].toString();
      final newRefresh = rotated['refresh_token'].toString();
      await tokenStore.writeTokens(
        accessToken: newAccess,
        refreshToken: newRefresh,
      );
      _accessToken = newAccess;
      _posture = AuthPostureClaims.decodeFromJwt(newAccess);
      notifyListeners();
    } catch (_) {
      // Do not invalidate an active session if optional posture refresh fails.
    }
  }

  Future<Map<String, dynamic>> requestEmailOtp(String email) async {
    final res = await api.request(
      '/auth/otp/email/request',
      method: 'POST',
      body: {'email': email, 'purpose': 'login'},
    );
    return (res as Map<String, dynamic>?) ?? <String, dynamic>{};
  }

  Future<void> verifyEmailOtp(String email, String code) async {
    _sessionExpired = false;
    final tokenResp = await api.request(
      '/auth/mobile/otp/email/verify',
      method: 'POST',
      body: {'email': email, 'code': code, 'purpose': 'login'},
    ) as Map<String, dynamic>;
    await _completeTokenSession(tokenResp);
  }

  Future<Map<String, dynamic>> requestPhoneOtp(String phone) async {
    final res = await api.request(
      '/auth/otp/phone/request',
      method: 'POST',
      body: {'phone': phone, 'purpose': 'login', 'country_code': '+91'},
    );
    return (res as Map<String, dynamic>?) ?? <String, dynamic>{};
  }

  Future<void> verifyPhoneOtp(String phone, String code) async {
    _sessionExpired = false;
    final tokenResp = await api.request(
      '/auth/mobile/otp/phone/verify',
      method: 'POST',
      body: {
        'phone': phone,
        'code': code,
        'purpose': 'login',
        'country_code': '+91',
      },
    ) as Map<String, dynamic>;
    await _completeTokenSession(tokenResp);
  }

  static const String defaultGoogleMobileRedirectUri = String.fromEnvironment(
    'ARTHA_GOOGLE_MOBILE_REDIRECT_URI',
    defaultValue: 'http://127.0.0.1:3000/auth/google/callback',
  );

  Future<Map<String, dynamic>> startGoogleOidc({
    String redirectUri = defaultGoogleMobileRedirectUri,
  }) async {
    final encoded = Uri.encodeQueryComponent(redirectUri);
    final res = await api.request('/auth/mobile/google/start?redirect_uri=$encoded');
    return (res as Map<String, dynamic>?) ?? <String, dynamic>{};
  }

  Future<MfaChallengeState?> completeGoogleOidc({
    required String code,
    required String state,
    required String bindingSecret,
    String redirectUri = defaultGoogleMobileRedirectUri,
  }) async {
    _sessionExpired = false;
    final resp = await api.request(
      '/auth/mobile/google/callback',
      method: 'POST',
      body: {
        'code': code,
        'state': state,
        'redirect_uri': redirectUri,
        'binding_secret': bindingSecret,
      },
    ) as Map<String, dynamic>;
    if (resp['mfa_required'] == true) {
      return MfaChallengeState.fromJson(resp);
    }
    await _completeTokenSession(resp);
    return null;
  }

  Future<bool> restoreSession() async {
    if (_restoringSession) return false;
    _restoringSession = true;
    _restoreError = null;
    notifyListeners();

    try {
      final refresh = await tokenStore.readRefreshToken();
      if (refresh == null || refresh.isEmpty) {
        return false;
      }
      final rotated = await api.request(
        '/auth/mobile/refresh',
        method: 'POST',
        body: {'refresh_token': refresh},
      ) as Map<String, dynamic>;
      await _completeTokenSession(rotated);
      return true;
    } on ApiException catch (e) {
      if (e.statusCode == 401 || e.statusCode == 403 || e.statusCode == 422) {
        await tokenStore.clear();
        _accessToken = null;
        _user = null;
        _posture = AuthPostureClaims.empty();
        _sessionExpired = false;
      } else {
        // Keep refresh token on temporary server/network errors (e.g. 503/504).
        _restoreError = e.message;
      }
      return false;
    } catch (_) {
      _restoreError = 'Unable to reach ARTHA backend during startup restore.';
      return false;
    } finally {
      _restoringSession = false;
      notifyListeners();
    }
  }

  Future<List<Map<String, dynamic>>> listSessions() async {
    final res = await api.request('/auth/sessions', token: _accessToken);
    final items = res as List<dynamic>? ?? const [];
    return items.whereType<Map<String, dynamic>>().toList();
  }

  Future<void> revokeSession(String sessionId) async {
    await api.request(
      '/auth/sessions/$sessionId',
      method: 'DELETE',
      token: _accessToken,
    );
  }

  Future<String?> refreshSession() async {
    if (_refreshCompleter != null) {
      return _refreshCompleter!.future;
    }
    final completer = Completer<String?>();
    _refreshCompleter = completer;

    try {
      final refresh = await tokenStore.readRefreshToken();
      if (refresh == null || refresh.isEmpty) {
        await handleUnauthorized();
        completer.complete(null);
        return null;
      }
      final rotated = await api.request(
        '/auth/mobile/refresh',
        method: 'POST',
        body: {'refresh_token': refresh},
      ) as Map<String, dynamic>;
      final newAccess = rotated['access_token'].toString();
      final newRefresh = rotated['refresh_token'].toString();
      await tokenStore.writeTokens(
        accessToken: newAccess,
        refreshToken: newRefresh,
      );
      _accessToken = newAccess;
      _posture = AuthPostureClaims.decodeFromJwt(newAccess);
      _sessionExpired = false;
      notifyListeners();
      completer.complete(newAccess);
      return newAccess;
    } catch (_) {
      await handleUnauthorized();
      completer.complete(null);
      return null;
    } finally {
      _refreshCompleter = null;
    }
  }

  Future<void> handleUnauthorized() async {
    await tokenStore.clear();
    _accessToken = null;
    _user = null;
    _posture = AuthPostureClaims.empty();
    _sessionExpired = true;
    notifyListeners();
  }

  Future<void> logout() async {
    final refresh = await tokenStore.readRefreshToken();
    if (refresh != null && refresh.isNotEmpty) {
      try {
        await api.request(
          '/auth/mobile/logout',
          method: 'POST',
          body: {'refresh_token': refresh},
        );
      } catch (_) {
        // Clear local secure storage even if network fails.
      }
    }
    await tokenStore.clear();
    _accessToken = null;
    _user = null;
    _posture = AuthPostureClaims.empty();
    _sessionExpired = false;
    notifyListeners();
  }
}
