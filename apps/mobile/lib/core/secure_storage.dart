import 'package:flutter_secure_storage/flutter_secure_storage.dart';

abstract class SecureTokenStore {
  Future<void> writeTokens({
    required String accessToken,
    required String refreshToken,
  });
  Future<String?> readAccessToken();
  Future<String?> readRefreshToken();
  Future<void> clear();
}

/// Platform-backed encrypted storage (Android Keystore / iOS Keychain).
/// Only the refresh token is persisted; access tokens remain strictly in memory.
class FlutterSecureStorageStore implements SecureTokenStore {
  static const _legacyAccessKey = 'artha_access_token';
  static const _refreshKey = 'artha_refresh_token';

  String? _inMemoryAccessToken;

  final FlutterSecureStorage _storage = const FlutterSecureStorage(
    aOptions: AndroidOptions(encryptedSharedPreferences: true),
    iOptions: IOSOptions(accessibility: KeychainAccessibility.first_unlock),
  );

  @override
  Future<void> writeTokens({
    required String accessToken,
    required String refreshToken,
  }) async {
    _inMemoryAccessToken = accessToken;
    try {
      await _storage.delete(key: _legacyAccessKey);
      await _storage.write(key: _refreshKey, value: refreshToken);
    } catch (_) {
      // Fallback: keep in-memory access token even if platform keystore write fails.
    }
  }

  @override
  Future<String?> readAccessToken() async => _inMemoryAccessToken;

  @override
  Future<String?> readRefreshToken() async {
    try {
      return await _storage.read(key: _refreshKey);
    } catch (_) {
      // Recover cleanly if Android Keystore / EncryptedSharedPreferences cannot decrypt.
      try {
        await _storage.deleteAll();
      } catch (_) {}
      return null;
    }
  }

  @override
  Future<void> clear() async {
    _inMemoryAccessToken = null;
    try {
      await _storage.deleteAll();
    } catch (_) {}
  }

  /// Clears persisted keychain tokens on a fresh iOS reinstall when [isFirstRun]
  /// reports true (e.g. backed by UserDefaults/SharedPreferences).
  Future<void> clearOnReinstallIfNeeded(Future<bool> Function() isFirstRun) async {
    if (await isFirstRun()) {
      await clear();
    }
  }
}

/// In-memory token store for deterministic unit/widget testing.
class InMemoryTokenStore implements SecureTokenStore {
  String? _access;
  String? _refresh;

  @override
  Future<void> writeTokens({
    required String accessToken,
    required String refreshToken,
  }) async {
    _access = accessToken;
    _refresh = refreshToken;
  }

  @override
  Future<String?> readAccessToken() async => _access;

  @override
  Future<String?> readRefreshToken() async => _refresh;

  @override
  Future<void> clear() async {
    _access = null;
    _refresh = null;
  }
}
