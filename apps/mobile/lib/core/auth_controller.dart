import 'dart:async';
import 'package:flutter/foundation.dart';

import 'api_client.dart';
import 'secure_storage.dart';

class UserProfile {
  final String id;
  final String? email;
  final String? displayName;
  final String role;
  final String status;

  UserProfile({
    required this.id,
    this.email,
    this.displayName,
    required this.role,
    required this.status,
  });

  factory UserProfile.fromJson(Map<String, dynamic> json) {
    return UserProfile(
      id: json['id'].toString(),
      email: json['email']?.toString(),
      displayName: json['display_name']?.toString(),
      role: (json['role'] ?? 'customer').toString(),
      status: (json['status'] ?? 'active').toString(),
    );
  }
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

  Future<void> login(String identifier, String password) async {
    _sessionExpired = false;
    final tokenResp = await api.request(
      '/auth/mobile/login',
      method: 'POST',
      body: {'identifier': identifier, 'password': password},
    ) as Map<String, dynamic>;

    final access = tokenResp['access_token'].toString();
    final refresh = tokenResp['refresh_token'].toString();

    final profileJson = await api.request(
      '/users/me',
      token: access,
    ) as Map<String, dynamic>;

    await tokenStore.writeTokens(accessToken: access, refreshToken: refresh);
    _accessToken = access;
    _user = UserProfile.fromJson(profileJson);
    notifyListeners();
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
