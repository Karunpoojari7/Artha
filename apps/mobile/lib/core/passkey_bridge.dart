import 'package:flutter/foundation.dart';
import 'package:passkeys/authenticator.dart';
import 'package:passkeys/types.dart';

/// Normalized exception thrown by [PasskeyBridge] when native platform
/// WebAuthn / Credential Manager operations fail or are cancelled.
class PasskeyBridgeException implements Exception {
  final String code;
  final String message;

  const PasskeyBridgeException(this.code, this.message);

  @override
  String toString() => 'PasskeyBridgeException($code): $message';
}

/// Abstraction over platform WebAuthn / Credential Manager APIs
/// (Android Credential Manager & iOS AuthenticationServices).
abstract class PasskeyBridge {
  Future<Map<String, dynamic>> register(Map<String, dynamic> options);
  Future<Map<String, dynamic>> authenticate(Map<String, dynamic> options);
}

/// Production implementation backed by `package:passkeys` (`PasskeyAuthenticator`).
class NativePasskeyBridge implements PasskeyBridge {
  final PasskeyAuthenticator _authenticator;

  NativePasskeyBridge({PasskeyAuthenticator? authenticator})
      : _authenticator = authenticator ?? PasskeyAuthenticator();

  @override
  Future<Map<String, dynamic>> register(Map<String, dynamic> options) async {
    _validateRpId(options);
    try {
      final request = RegisterRequestType.fromJson(options);
      final response = await _authenticator.register(request);
      return response.toJson();
    } on AuthenticatorException catch (e) {
      throw _mapAuthenticatorException(e);
    } catch (e) {
      throw _mapGenericError('Passkey registration failed', e);
    }
  }

  @override
  Future<Map<String, dynamic>> authenticate(Map<String, dynamic> options) async {
    _validateRpId(options);
    try {
      final request = AuthenticateRequestType.fromJson(options);
      final response = await _authenticator.authenticate(request);
      return response.toJson();
    } on AuthenticatorException catch (e) {
      throw _mapAuthenticatorException(e);
    } catch (e) {
      throw _mapGenericError('Passkey authentication failed', e);
    }
  }

  void _validateRpId(Map<String, dynamic> options) {
    final rp = options['rp'];
    final rawRpId = (rp is Map ? rp['id'] : options['rpId'])?.toString().trim() ?? '';
    final isIp = RegExp(r'^\d{1,3}(\.\d{1,3}){3}$').hasMatch(rawRpId) ||
        rawRpId.contains(':');
    final hasInvalidChars =
        rawRpId.contains('://') || rawRpId.contains('/') || rawRpId.contains(':');
    if (rawRpId.isEmpty || rawRpId.toLowerCase() == 'localhost' || isIp || hasInvalidChars) {
      final detail = kDebugMode && rawRpId.isNotEmpty ? ' (rp.id="$rawRpId")' : '';
      throw PasskeyBridgeException(
        'PASSKEY_RP_ID_MISCONFIGURED',
        'Passkeys require a valid HTTPS domain and Digital Asset Links (assetlinks.json) for this build$detail.',
      );
    }
  }

  @visibleForTesting
  PasskeyBridgeException mapRawErrorForTest(String rawError) =>
      _mapGenericError('Passkey operation failed', rawError);

  PasskeyBridgeException _mapGenericError(String prefix, Object error) {
    final raw = error.toString();
    final lower = raw.toLowerCase();
    if (lower.contains('type_data_error') ||
        lower.contains('rp id cannot be validated') ||
        lower.contains('android-unhandled')) {
      final debugSuffix = kDebugMode ? ' [debug: TYPE_DATA_ERROR / RP ID validation]' : '';
      return PasskeyBridgeException(
        'PASSKEY_RP_ID_VALIDATION_FAILED',
        'Passkey setup is not available for this server domain. Configure a valid HTTPS domain and Digital Asset Links (assetlinks.json).$debugSuffix',
      );
    }
    return PasskeyBridgeException(
      'PASSKEY_ERROR',
      kDebugMode ? '$prefix: $raw' : '$prefix. Please try again or use another sign-in method.',
    );
  }

  PasskeyBridgeException _mapAuthenticatorException(AuthenticatorException e) {
    if (e is PasskeyAuthCancelledException) {
      return const PasskeyBridgeException(
        'PASSKEY_CANCELLED',
        'Passkey prompt was cancelled.',
      );
    }
    if (e is NoCredentialsAvailableException) {
      return const PasskeyBridgeException(
        'PASSKEY_NO_CREDENTIALS',
        'No passkey found on this device for ARTHA. Sign in with another method or register a passkey in Security Settings.',
      );
    }
    if (e is DeviceNotSupportedException || e is PasskeyUnsupportedException) {
      return const PasskeyBridgeException(
        'PASSKEY_UNSUPPORTED',
        'Passkeys are not supported on this device or OS version.',
      );
    }
    if (e is NoCreateOptionException) {
      return const PasskeyBridgeException(
        'PASSKEY_NO_CREATE_OPTION',
        'No passkey provider is enabled on this device. Enable a credential provider in device settings.',
      );
    }
    if (e is MissingGoogleSignInException) {
      return const PasskeyBridgeException(
        'PASSKEY_MISSING_GOOGLE_SIGN_IN',
        'Sign in to a Google account on this Android device to sync passkeys.',
      );
    }
    if (e is SyncAccountNotAvailableException) {
      return const PasskeyBridgeException(
        'PASSKEY_SYNC_UNAVAILABLE',
        'Passkey sync account is unavailable on this device or emulator.',
      );
    }
    if (e is DomainNotAssociatedException) {
      return PasskeyBridgeException(
        'PASSKEY_DOMAIN_NOT_ASSOCIATED',
        'App domain is not associated with the relying party (${e.message ?? 'assetlinks.json / associated domains'}).',
      );
    }
    if (e is ExcludeCredentialsCanNotBeRegisteredException) {
      return const PasskeyBridgeException(
        'PASSKEY_ALREADY_REGISTERED',
        'This passkey is already registered on this device.',
      );
    }
    if (e is TimeoutException) {
      return const PasskeyBridgeException(
        'PASSKEY_TIMEOUT',
        'Passkey request timed out. Please try again.',
      );
    }
    if (e is MalformedBase64Url) {
      return PasskeyBridgeException(
        'PASSKEY_MALFORMED_REQUEST',
        e.toString(),
      );
    }
    final raw = e.toString();
    final lower = raw.toLowerCase();
    if (lower.contains('type_data_error') ||
        lower.contains('rp id cannot be validated') ||
        lower.contains('android-unhandled')) {
      final debugSuffix = kDebugMode ? ' [debug: TYPE_DATA_ERROR / RP ID validation]' : '';
      return PasskeyBridgeException(
        'PASSKEY_RP_ID_VALIDATION_FAILED',
        'Passkey setup is not available for this server domain. Configure a valid HTTPS domain and Digital Asset Links (assetlinks.json).$debugSuffix',
      );
    }
    return PasskeyBridgeException(
      'PASSKEY_ERROR',
      kDebugMode
          ? 'Passkey operation failed: $e'
          : 'Passkey operation failed. Please try again or use another sign-in method.',
    );
  }
}
