import 'dart:async';
import 'package:flutter/foundation.dart';

import 'api_client.dart';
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

String mapMobileAuthError(Object error) {
  if (error is ApiException) {
    switch (error.code) {
      case 'GOOGLE_OIDC_NOT_CONFIGURED':
        return 'Google sign-in is not configured on this server.';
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
      default:
        return error.message.isNotEmpty ? error.message : 'Authentication failed.';
    }
  }
  return 'Unable to connect to ARTHA backend. Check your network and server URL.';
}

class AuthController extends ChangeNotifier {
  final ArthaApiClient api;
  final SecureTokenStore tokenStore;

  UserProfile? _user;
  String? _accessToken;
  bool _sessionExpired = false;
  Completer<String?>? _refreshCompleter;

  AuthController({
    required this.api,
    required this.tokenStore,
  }) {
    api.onRefreshToken = refreshSession;
    api.onUnauthorized = handleUnauthorized;
  }

  UserProfile? get user => _user;
  String? get accessToken => _accessToken;
  bool get isAuthenticated => _accessToken != null && _user != null;
  bool get sessionExpired => _sessionExpired;
  bool get isAnalystOrAdmin {
    final r = (_user?.role ?? '').toLowerCase();
    return r == 'analyst' || r == 'admin';
  }

  Future<void> _completeTokenSession(Map<String, dynamic> tokenResp) async {
    final access = tokenResp['access_token'].toString();
    final refresh = tokenResp['refresh_token'].toString();

    final profileJson = await api.request(
      '/users/me',
      token: access,
    ) as Map<String, dynamic>;

    await tokenStore.writeTokens(accessToken: access, refreshToken: refresh);
    _accessToken = access;
    _user = UserProfile.fromJson(profileJson);
    _sessionExpired = false;
    notifyListeners();
  }

  Future<void> login(String identifier, String password) async {
    _sessionExpired = false;
    final tokenResp = await api.request(
      '/auth/mobile/login',
      method: 'POST',
      body: {'identifier': identifier, 'password': password},
    ) as Map<String, dynamic>;
    await _completeTokenSession(tokenResp);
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

  Future<Map<String, dynamic>> startGoogleOidc({
    String redirectUri = 'http://10.0.2.2:3000/auth/google/callback',
  }) async {
    final encoded = Uri.encodeQueryComponent(redirectUri);
    final res = await api.request('/auth/google/start?redirect_uri=$encoded');
    return (res as Map<String, dynamic>?) ?? <String, dynamic>{};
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
    _sessionExpired = false;
    notifyListeners();
  }
}
