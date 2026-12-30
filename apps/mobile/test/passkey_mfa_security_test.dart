import 'dart:convert';

import 'package:artha_mobile/core/api_client.dart';
import 'package:artha_mobile/core/auth_controller.dart';
import 'package:artha_mobile/core/passkey_bridge.dart';
import 'package:artha_mobile/core/secure_storage.dart';
import 'package:artha_mobile/main.dart';
import 'package:artha_mobile/screens/security_settings_screen.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:qr_flutter/qr_flutter.dart';

class FakePasskeyBridge implements PasskeyBridge {
  Map<String, dynamic>? lastAuthOptions;
  Map<String, dynamic>? lastRegisterOptions;
  PasskeyBridgeException? authError;
  PasskeyBridgeException? registerError;

  @override
  Future<Map<String, dynamic>> authenticate(Map<String, dynamic> options) async {
    lastAuthOptions = options;
    if (authError != null) throw authError!;
    return {
      'id': 'cred-1',
      'rawId': 'cred-1',
      'type': 'public-key',
      'response': {
        'clientDataJSON': 'Y2xpZW50RGF0YQ',
        'authenticatorData': 'YXV0aERhdGE',
        'signature': 'c2ln',
        'userHandle': 'dXNlci0x',
      },
    };
  }

  @override
  Future<Map<String, dynamic>> register(Map<String, dynamic> options) async {
    lastRegisterOptions = options;
    if (registerError != null) throw registerError!;
    return {
      'id': 'cred-new',
      'rawId': 'cred-new',
      'type': 'public-key',
      'response': {
        'clientDataJSON': 'Y2xpZW50RGF0YQ',
        'attestationObject': 'YXR0ZXN0',
        'transports': ['internal'],
      },
    };
  }
}

String _makeJwt(Map<String, dynamic> claims) {
  final header = base64Url.encode(utf8.encode(jsonEncode({'alg': 'HS256', 'typ': 'JWT'})));
  final payload = base64Url.encode(utf8.encode(jsonEncode(claims)));
  return '$header.$payload.sig';
}

void main() {
  testWidgets('Passkey primary sign-in & cancelled prompt handling', (tester) async {
    final bridge = FakePasskeyBridge();
    bridge.authError = const PasskeyBridgeException(
      'PASSKEY_CANCELLED',
      'Passkey prompt was cancelled.',
    );

    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/passkeys/authenticate/options')) {
        return http.Response(
          jsonEncode({
            'challenge_id': 'ch-1',
            'options': {'challenge': 'YWJjZA', 'rpId': 'artha.local'},
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/mobile/passkeys/authenticate/verify')) {
        return http.Response(
          jsonEncode({
            'access_token': _makeJwt({
              'sub': 'u-analyst',
              'amr': ['webauthn', 'uv'],
              'mfa_verified': true,
              'mfa_level': 'passkey_uv',
              'mfa_enrollment_required': false,
            }),
            'refresh_token': 'ref-pk-1',
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({
            'id': 'u-analyst',
            'email': 'analyst@artha.in',
            'role': 'analyst',
            'status': 'active',
          }),
          200,
        );
      }
      return http.Response(jsonEncode({'items': []}), 200);
    });

    final auth = AuthController(
      api: ArthaApiClient(baseUrl: 'http://10.0.2.2:8000/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
      passkeyBridge: bridge,
    );

    await tester.pumpWidget(
      ArthaMobileApp(auth: auth, initialStage: AppFlowStage.login),
    );
    await tester.pumpAndSettle();

    // Cancelled passkey prompt shows friendly error and stays on login
    await tester.tap(find.text('Sign in with Passkey'));
    await tester.pumpAndSettle();
    expect(find.text('Passkey prompt was cancelled.'), findsOneWidget);
    expect(auth.isAuthenticated, isFalse);

    // Succeeds when user completes passkey verification
    bridge.authError = null;
    await tester.tap(find.text('Sign in with Passkey'));
    await tester.pumpAndSettle();
    expect(auth.isAuthenticated, isTrue);
    expect(auth.mfaVerified, isTrue);
    expect(auth.posture.amr, contains('webauthn'));
    expect(find.text('ARTHA INTEL Summary'), findsOneWidget);
  });

  testWidgets('Password login -> MFA challenge -> TOTP verification', (tester) async {
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(
          jsonEncode({
            'mfa_required': true,
            'mfa_challenge_token': 'mfa-tok-1',
            'available_methods': ['totp', 'recovery_code'],
            'expires_in': 300,
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/mobile/mfa/verify')) {
        final body = jsonDecode(req.body) as Map<String, dynamic>;
        expect(body['mfa_challenge_token'], 'mfa-tok-1');
        expect(body['totp_code'], '654321');
        return http.Response(
          jsonEncode({
            'access_token': _makeJwt({
              'sub': 'u-analyst',
              'amr': ['pwd', 'totp'],
              'mfa_verified': true,
              'mfa_level': 'totp',
              'mfa_enrollment_required': false,
            }),
            'refresh_token': 'ref-mfa-1',
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({
            'id': 'u-analyst',
            'email': 'analyst@artha.in',
            'role': 'analyst',
            'status': 'active',
          }),
          200,
        );
      }
      return http.Response(jsonEncode({'items': []}), 200);
    });

    final auth = AuthController(
      api: ArthaApiClient(baseUrl: 'http://10.0.2.2:8000/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
      passkeyBridge: FakePasskeyBridge(),
    );

    await tester.pumpWidget(
      ArthaMobileApp(auth: auth, initialStage: AppFlowStage.login),
    );
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).at(0), 'analyst@artha.in');
    await tester.enterText(find.byType(TextField).at(1), 'SecurePass!123');
    await tester.tap(find.text('Sign in with ARTHA GUARD'));
    await tester.pumpAndSettle();

    expect(find.text('Multi-Factor Verification'), findsOneWidget);
    await tester.enterText(find.byType(TextField).first, '654321');
    await tester.tap(find.text('Verify & Sign In'));
    await tester.pumpAndSettle();

    expect(auth.isAuthenticated, isTrue);
    expect(find.text('ARTHA INTEL Summary'), findsOneWidget);
  });

  testWidgets('Analyst mandatory MFA enrollment gate -> Passkey registration unlocks home',
      (tester) async {
    var enrolled = false;
    final bridge = FakePasskeyBridge();

    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(
          jsonEncode({
            'access_token': _makeJwt({
              'sub': 'u-new-analyst',
              'amr': ['pwd'],
              'mfa_verified': false,
              'mfa_level': 'none',
              'mfa_enrollment_required': true,
            }),
            'refresh_token': 'ref-gate-1',
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({
            'id': 'u-new-analyst',
            'email': 'new.analyst@artha.in',
            'role': 'analyst',
            'status': 'active',
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/passkeys') && req.method == 'GET') {
        return http.Response(
          jsonEncode(
            enrolled
                ? [
                    {
                      'id': 'pk-1',
                      'credential_id': 'cred-new',
                      'device_name': 'ARTHA Android Passkey',
                      'transports': ['internal'],
                      'sign_count': 0,
                      'backup_eligible': true,
                      'backup_state': true,
                    }
                  ]
                : [],
          ),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/totp/status')) {
        return http.Response(jsonEncode({'enabled': false}), 200);
      }
      if (req.url.path.endsWith('/auth/recovery/codes/status')) {
        return http.Response(jsonEncode({'remaining_count': 0}), 200);
      }
      if (req.url.path.endsWith('/auth/passkeys/register/options')) {
        return http.Response(
          jsonEncode({
            'challenge_id': 'reg-ch-1',
            'options': {
              'challenge': 'YWJjZA',
              'rp': {'id': 'artha.local', 'name': 'ARTHA'},
              'user': {
                'id': 'dXNlci0x',
                'name': 'new.analyst@artha.in',
                'displayName': 'Analyst',
              },
              'excludeCredentials': [],
            },
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/passkeys/register/verify')) {
        enrolled = true;
        return http.Response(
          jsonEncode({
            'id': 'pk-1',
            'credential_id': 'cred-new',
            'device_name': 'ARTHA Android Passkey',
            'transports': ['internal'],
            'sign_count': 0,
            'backup_eligible': true,
            'backup_state': true,
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/mobile/refresh')) {
        return http.Response(
          jsonEncode({
            'access_token': _makeJwt({
              'sub': 'u-new-analyst',
              'amr': ['pwd', 'webauthn'],
              'mfa_verified': true,
              'mfa_level': 'passkey_uv',
              'mfa_enrollment_required': false,
            }),
            'refresh_token': 'ref-gate-2',
          }),
          200,
        );
      }
      return http.Response(jsonEncode({'items': []}), 200);
    });

    final auth = AuthController(
      api: ArthaApiClient(baseUrl: 'http://10.0.2.2:8000/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
      passkeyBridge: bridge,
    );

    await tester.pumpWidget(
      ArthaMobileApp(auth: auth, initialStage: AppFlowStage.login),
    );
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).at(0), 'new.analyst@artha.in');
    await tester.enterText(find.byType(TextField).at(1), 'SecurePass!123');
    await tester.tap(find.text('Sign in with ARTHA GUARD'));
    await tester.pumpAndSettle();

    expect(find.byType(SecuritySettingsScreen), findsOneWidget);
    expect(find.textContaining('Mandatory MFA Enrollment Required'), findsOneWidget);

    await tester.tap(find.text('Register Passkey on This Device'));
    await tester.pumpAndSettle();

    expect(auth.mfaEnrollmentRequired, isFalse);
    expect(find.text('ARTHA INTEL Summary'), findsOneWidget);
  });

  testWidgets('SecuritySettingsScreen TOTP QR enrollment & recovery codes view-once',
      (tester) async {
    var totpEnabled = false;
    var remainingCodes = 0;

    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(
          jsonEncode({
            'access_token': _makeJwt({'sub': 'u-cust', 'mfa_verified': false}),
            'refresh_token': 'ref-cust',
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({
            'id': 'u-cust',
            'email': 'cust@artha.in',
            'role': 'customer',
            'status': 'active',
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/passkeys') && req.method == 'GET') {
        return http.Response(jsonEncode([]), 200);
      }
      if (req.url.path.endsWith('/auth/totp/status')) {
        return http.Response(jsonEncode({'enabled': totpEnabled}), 200);
      }
      if (req.url.path.endsWith('/auth/totp/enroll/start')) {
        return http.Response(
          jsonEncode({
            'manual_entry_key': 'JBSWY3DPEHPK3PXP',
            'provisioning_uri':
                'otpauth://totp/ARTHA:cust%40artha.in?secret=JBSWY3DPEHPK3PXP&issuer=ARTHA',
            'issuer': 'ARTHA',
            'account_name': 'cust@artha.in',
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/totp/enroll/confirm')) {
        totpEnabled = true;
        return http.Response(
          jsonEncode({'enabled': true, 'verified_at': '2026-12-24T12:00:00Z'}),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/recovery/codes/status')) {
        return http.Response(jsonEncode({'remaining_count': remainingCodes}), 200);
      }
      if (req.url.path.endsWith('/auth/recovery/codes/generate')) {
        remainingCodes = 10;
        return http.Response(
          jsonEncode({
            'batch_id': 'batch-1',
            'codes': ['AAAA-1111-BBBB', 'CCCC-2222-DDDD'],
            'count': 2,
          }),
          200,
        );
      }
      return http.Response(jsonEncode([]), 200);
    });

    final auth = AuthController(
      api: ArthaApiClient(baseUrl: 'http://10.0.2.2:8000/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
      passkeyBridge: FakePasskeyBridge(),
    );
    await auth.login('cust@artha.in', 'SecurePass!123');

    await tester.pumpWidget(
      MaterialApp(home: SecuritySettingsScreen(auth: auth)),
    );
    await tester.pumpAndSettle();

    // Start TOTP enrollment -> QR + manual key visible
    await tester.ensureVisible(find.text('Set Up Authenticator App'));
    await tester.tap(find.text('Set Up Authenticator App'));
    await tester.pumpAndSettle();
    expect(find.byType(QrImageView), findsOneWidget);
    expect(find.textContaining('JBSWY3DPEHPK3PXP'), findsOneWidget);

    await tester.ensureVisible(
      find.widgetWithText(TextField, 'Enter 6-digit confirmation code'),
    );
    await tester.enterText(
      find.widgetWithText(TextField, 'Enter 6-digit confirmation code'),
      '123456',
    );
    await tester.ensureVisible(find.text('Confirm & Enable TOTP'));
    await tester.tap(find.text('Confirm & Enable TOTP'));
    await tester.pumpAndSettle();
    expect(find.text('Enabled'), findsOneWidget);

    // Generate recovery codes -> displayed once then cleared
    await tester.ensureVisible(find.text('Generate Recovery Codes'));
    await tester.tap(find.text('Generate Recovery Codes'));
    await tester.pumpAndSettle();
    expect(find.textContaining('AAAA-1111-BBBB'), findsOneWidget);
    await tester.ensureVisible(find.text('Done'));
    await tester.tap(find.text('Done'));
    await tester.pumpAndSettle();
    expect(find.textContaining('AAAA-1111-BBBB'), findsNothing);
    expect(find.text('10 left'), findsOneWidget);
  });

  testWidgets('Passkey-loss recovery flow signs in and revokes lost passkeys',
      (tester) async {
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/recovery/verify-code')) {
        final body = jsonDecode(req.body) as Map<String, dynamic>;
        expect(body['recovery_code'], 'AAAA-1111-BBBB');
        expect(body['revoke_lost_passkeys'], isTrue);
        return http.Response(
          jsonEncode({
            'access_token': _makeJwt({
              'sub': 'u-cust',
              'amr': ['pwd', 'recovery_code'],
              'mfa_verified': true,
              'mfa_level': 'recovery',
              'mfa_enrollment_required': false,
            }),
            'refresh_token': 'ref-rec-1',
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({
            'id': 'u-cust',
            'email': 'cust@artha.in',
            'role': 'customer',
            'status': 'active',
          }),
          200,
        );
      }
      return http.Response(jsonEncode([]), 200);
    });

    final auth = AuthController(
      api: ArthaApiClient(baseUrl: 'http://10.0.2.2:8000/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
      passkeyBridge: FakePasskeyBridge(),
    );

    await tester.pumpWidget(
      ArthaMobileApp(auth: auth, initialStage: AppFlowStage.login),
    );
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField).at(0), 'cust@artha.in');
    await tester.enterText(find.byType(TextField).at(1), 'SecurePass!123');
    await tester.tap(find.text('Lost your passkey? Use Recovery Code'));
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.byType(TextField).at(2));
    await tester.enterText(find.byType(TextField).at(2), 'AAAA-1111-BBBB');
    await tester.ensureVisible(
      find.text('Recover Account & Revoke Lost Passkeys'),
    );
    await tester.tap(find.text('Recover Account & Revoke Lost Passkeys'));
    await tester.pumpAndSettle();

    expect(auth.isAuthenticated, isTrue);
    expect(auth.posture.amr, contains('recovery_code'));
    expect(find.text('ARTHA Protection'), findsOneWidget);
  });

  testWidgets('Mobile Google OIDC uses custom scheme in.artha.mobile://auth/google/callback',
      (tester) async {
    String? requestedRedirectUri;
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/google/start')) {
        requestedRedirectUri = req.url.queryParameters['redirect_uri'];
        return http.Response(
          jsonEncode({
            'authorization_url': 'https://accounts.google.com/o/oauth2/v2/auth?state=st-1',
            'state': 'st-1',
            'binding_secret': 'bind-sec-1234567890',
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/mobile/google/callback')) {
        final body = jsonDecode(req.body) as Map<String, dynamic>;
        expect(body['redirect_uri'], 'http://127.0.0.1:3000/auth/google/callback');
        expect(body['binding_secret'], 'bind-sec-1234567890');
        return http.Response(
          jsonEncode({
            'access_token': _makeJwt({'sub': 'u-g', 'amr': ['google'], 'mfa_verified': false}),
            'refresh_token': 'ref-g-1',
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({'id': 'u-g', 'email': 'g@artha.in', 'role': 'customer', 'status': 'active'}),
          200,
        );
      }
      return http.Response(jsonEncode([]), 200);
    });

    final auth = AuthController(
      api: ArthaApiClient(baseUrl: 'http://10.0.2.2:8001/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
      passkeyBridge: FakePasskeyBridge(),
    );

    final startRes = await auth.startGoogleOidc();
    expect(requestedRedirectUri, 'http://127.0.0.1:3000/auth/google/callback');
    expect(startRes['binding_secret'], 'bind-sec-1234567890');

    final mfa = await auth.completeGoogleOidc(
      code: 'auth-code-1',
      state: 'st-1',
      bindingSecret: 'bind-sec-1234567890',
    );
    expect(mfa, isNull);
    expect(auth.isAuthenticated, isTrue);
  });

  test('NativePasskeyBridge rejects localhost/IP rp.id and normalizes TYPE_DATA_ERROR', () async {
    final bridge = NativePasskeyBridge();

    await expectLater(
      bridge.register({'rp': {'id': 'localhost', 'name': 'ARTHA'}}),
      throwsA(
        isA<PasskeyBridgeException>()
            .having((e) => e.code, 'code', 'PASSKEY_RP_ID_MISCONFIGURED'),
      ),
    );

    await expectLater(
      bridge.register({'rp': {'id': '10.0.2.2', 'name': 'ARTHA'}}),
      throwsA(
        isA<PasskeyBridgeException>()
            .having((e) => e.code, 'code', 'PASSKEY_RP_ID_MISCONFIGURED'),
      ),
    );

    final mapped = bridge.mapRawErrorForTest(
      'PlatformException(android-unhandled, TYPE_DATA_ERROR: RP ID cannot be validated, null, null)',
    );
    expect(mapped.code, 'PASSKEY_RP_ID_VALIDATION_FAILED');
    expect(
      mapped.message,
      contains('Passkey setup is not available for this server domain'),
    );
    expect(mapped.message, isNot(contains('android-unhandled')));
  });
}
