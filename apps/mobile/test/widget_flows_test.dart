import 'dart:convert';

import 'package:artha_mobile/core/api_client.dart';
import 'package:artha_mobile/core/auth_controller.dart';
import 'package:artha_mobile/core/secure_storage.dart';
import 'package:artha_mobile/main.dart';
import 'package:artha_mobile/screens/alerts_screen.dart';
import 'package:artha_mobile/screens/cases_screen.dart';
import 'package:artha_mobile/screens/connections_consents_screen.dart';
import 'package:artha_mobile/screens/customer_dashboard_screen.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  testWidgets('Splash -> Onboarding -> Login -> Analyst Dashboard flow', (tester) async {
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(jsonEncode({'access_token': 'acc-1', 'refresh_token': 'ref-1'}), 200);
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(jsonEncode({'id': 'u-1', 'email': 'analyst@artha.in', 'role': 'analyst', 'status': 'active'}), 200);
      }
      if (req.url.path.endsWith('/alerts/dashboard/metrics')) {
        return http.Response(jsonEncode({'total_alerts': 9, 'open_alerts': 4, 'by_severity': {'CRITICAL': 2}}), 200);
      }
      if (req.url.path.endsWith('/cases')) {
        return http.Response(jsonEncode({'items': []}), 200);
      }
      if (req.url.path.endsWith('/intel/overview')) {
        return http.Response(jsonEncode({'total_findings': 3, 'unreviewed_findings': 1}), 200);
      }
      return http.Response(jsonEncode({'items': []}), 200);
    });

    final auth = AuthController(
      api: ArthaApiClient(baseUrl: 'http://10.0.2.2:8000/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
    );

    await tester.pumpWidget(ArthaMobileApp(auth: auth));
    expect(find.text('Your money. Your intelligence.'), findsOneWidget);

    await tester.tap(find.text('Tap to continue'));
    await tester.pumpAndSettle();
    expect(find.text('Stay Ahead of Financial Threats'), findsOneWidget);

    await tester.tap(find.text('Skip'));
    await tester.pumpAndSettle();
    expect(find.text('Sign in to ARTHA'), findsOneWidget);

    await tester.enterText(find.byType(TextField).at(0), 'analyst@artha.in');
    await tester.enterText(find.byType(TextField).at(1), 'SecurePass!123');
    await tester.tap(find.text('Sign in with ARTHA GUARD'));
    await tester.pumpAndSettle();

    expect(find.text('9'), findsOneWidget);
    expect(find.text('ARTHA INTEL Summary'), findsOneWidget);
  });

  testWidgets('Email OTP -> OtpVerification -> Customer Dashboard & Google unconfigured state', (tester) async {
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/otp/email/request')) {
        return http.Response(jsonEncode({'status': 'otp_sent', 'resend_cooldown_seconds': 45}), 200);
      }
      if (req.url.path.endsWith('/auth/mobile/otp/email/verify')) {
        return http.Response(jsonEncode({'access_token': 'acc-otp', 'refresh_token': 'ref-otp'}), 200);
      }
      if (req.url.path.endsWith('/auth/mobile/google/start')) {
        return http.Response(
          jsonEncode({
            'error': {
              'code': 'GOOGLE_OIDC_NOT_CONFIGURED',
              'message': 'Google OIDC is not configured.',
            }
          }),
          503,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(jsonEncode({'id': 'u-cust', 'email': 'cust@artha.in', 'display_name': 'Karun', 'role': 'customer', 'status': 'active'}), 200);
      }
      if (req.url.path.endsWith('/alerts/dashboard/metrics')) {
        return http.Response(jsonEncode({'open_alerts': 0}), 200);
      }
      return http.Response(jsonEncode([]), 200);
    });

    final auth = AuthController(
      api: ArthaApiClient(baseUrl: 'http://10.0.2.2:8000/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
    );

    await tester.pumpWidget(ArthaMobileApp(auth: auth, initialStage: AppFlowStage.login));
    await tester.pumpAndSettle();

    // Google OIDC unconfigured check
    expect(find.text('Mobile OTP'), findsNothing);
    await tester.ensureVisible(find.text('Continue with Google'));
    await tester.tap(find.text('Continue with Google'));
    await tester.pumpAndSettle();
    expect(find.text('Google sign-in is not configured on this server.'), findsOneWidget);

    // Switch to Email OTP
    await tester.ensureVisible(find.text('Email OTP'));
    await tester.tap(find.text('Email OTP'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextField).first, 'cust@artha.in');
    await tester.tap(find.text('Send Email OTP'));
    await tester.pumpAndSettle();

    expect(find.text('Verify Email Address'), findsOneWidget);
    await tester.enterText(find.byType(TextField).first, '123456');
    await tester.tap(find.text('Verify & Sign In'));
    await tester.pumpAndSettle();

    expect(find.text('Welcome, Karun'), findsOneWidget);
    expect(find.text('ARTHA Protection'), findsOneWidget);
  });

  testWidgets('customer role cannot see Escalate button on Alert detail', (tester) async {
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(jsonEncode({'access_token': 'acc-c', 'refresh_token': 'ref-c'}), 200);
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(jsonEncode({'id': 'u-c', 'email': 'cust@artha.in', 'role': 'customer', 'status': 'active'}), 200);
      }
      if (req.url.path.endsWith('/alerts/a-1')) {
        return http.Response(jsonEncode({'id': 'a-1', 'title': 'Velocity Alert', 'severity': 'HIGH', 'status': 'NEW'}), 200);
      }
      if (req.url.path.endsWith('/alerts')) {
        return http.Response(
          jsonEncode({'items': [{'id': 'a-1', 'title': 'Velocity Alert', 'severity': 'HIGH', 'status': 'NEW'}]}),
          200,
        );
      }
      return http.Response(jsonEncode({'items': []}), 200);
    });

    final auth = AuthController(
      api: ArthaApiClient(baseUrl: 'http://localhost:8000/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
    );
    await auth.login('cust@artha.in', 'CustPass!123');

    await tester.pumpWidget(MaterialApp(home: Scaffold(body: AlertsScreen(auth: auth))));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Velocity Alert'));
    await tester.pumpAndSettle();

    expect(find.text('Acknowledge'), findsOneWidget);
    expect(find.text('Escalate'), findsNothing);
  });

  testWidgets('customer role sees lock icon instead of download on internal evidence', (tester) async {
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(jsonEncode({'access_token': 'acc-c', 'refresh_token': 'ref-c'}), 200);
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(jsonEncode({'id': 'u-c', 'email': 'cust@artha.in', 'role': 'customer', 'status': 'active'}), 200);
      }
      if (req.url.path.endsWith('/cases/c-1/report')) {
        return http.Response(
          jsonEncode({
            'evidence_items': [
              {'id': 'ev-1', 'title': 'Internal Bank Log', 'access_classification': 'internal', 'sha256_hash': 'abc'}
            ]
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/cases/c-1/timeline')) {
        return http.Response(jsonEncode({'items': []}), 200);
      }
      if (req.url.path.endsWith('/cases/c-1')) {
        return http.Response(jsonEncode({'id': 'c-1', 'title': 'Case Alpha', 'status': 'OPEN'}), 200);
      }
      if (req.url.path.endsWith('/cases')) {
        return http.Response(
          jsonEncode({'items': [{'id': 'c-1', 'title': 'Case Alpha', 'status': 'OPEN'}]}),
          200,
        );
      }
      return http.Response(jsonEncode({'items': []}), 200);
    });

    final auth = AuthController(
      api: ArthaApiClient(baseUrl: 'http://localhost:8000/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
    );
    await auth.login('cust@artha.in', 'CustPass!123');

    await tester.pumpWidget(MaterialApp(home: Scaffold(body: CasesScreen(auth: auth))));
    await tester.pumpAndSettle();

    await tester.tap(find.text('Case Alpha'));
    await tester.pumpAndSettle();

    expect(find.byIcon(Icons.lock_outline), findsOneWidget);
    expect(find.byIcon(Icons.verified_user_outlined), findsNothing);
  });

  testWidgets('Customer Home Hub and Drawer surface multi-model navigation without internal controls', (tester) async {
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(jsonEncode({'access_token': 'acc-c', 'refresh_token': 'ref-c'}), 200);
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(jsonEncode({'id': 'u-c', 'email': 'cust@artha.in', 'role': 'customer', 'status': 'active'}), 200);
      }
      return http.Response(jsonEncode({'items': []}), 200);
    });

    final auth = AuthController(
      api: ArthaApiClient(baseUrl: 'http://localhost:8000/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
    );
    await auth.login('cust@artha.in', 'CustPass!123');

    await tester.pumpWidget(MaterialApp(home: CustomerDashboardScreen(auth: auth)));
    await tester.pumpAndSettle();

    final homeScrollable = find.descendant(
      of: find.byType(RefreshIndicator),
      matching: find.byType(Scrollable),
    ).first;
    await tester.scrollUntilVisible(
      find.text('Protection & Intelligence Hub'),
      250,
      scrollable: homeScrollable,
    );
    await tester.pumpAndSettle();
    expect(find.text('Protection & Intelligence Hub'), findsOneWidget);
    expect(find.text('MODEL 1 · SCAM PROTECTION'), findsOneWidget);

    await tester.scrollUntilVisible(
      find.text('MODEL 2 · TRANSACTION INTELLIGENCE'),
      250,
      scrollable: homeScrollable,
    );
    await tester.pumpAndSettle();
    expect(find.text('MODEL 2 · TRANSACTION INTELLIGENCE'), findsOneWidget);

    await tester.scrollUntilVisible(
      find.text('ACCOUNT · SECURITY & SESSIONS'),
      250,
      scrollable: homeScrollable,
    );
    await tester.pumpAndSettle();
    expect(find.text('SENTINEL · RISK & ALERTS'), findsOneWidget);
    expect(find.text('ACCOUNT · SECURITY & SESSIONS'), findsOneWidget);
    expect(find.text('INTERNAL · ANALYST OPERATIONS'), findsNothing);

    await tester.tap(find.byTooltip('Menu'));
    await tester.pumpAndSettle();

    expect(find.text('Financial Crime Intelligence'), findsOneWidget);
    expect(find.text('Model 1 Scam Protection'), findsNothing);
    expect(find.text('Transaction Anomalies'), findsOneWidget);
    expect(find.text('Connections & Consents'), findsOneWidget);
    expect(find.text('Analyst Tx & INTEL Console'), findsNothing);
  });

  testWidgets('ConnectionsConsentsScreen shows status badges, 403 explanation, and confirmation before revoke', (tester) async {
    bool revoked = false;
    bool return403 = false;
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(jsonEncode({'access_token': 'acc-c', 'refresh_token': 'ref-c'}), 200);
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(jsonEncode({'id': 'u-c', 'email': 'cust@artha.in', 'role': 'customer', 'status': 'active'}), 200);
      }
      if (req.url.path.endsWith('/consents/con-1/revoke') && req.method == 'POST') {
        revoked = true;
        return http.Response(jsonEncode({'id': 'con-1', 'status': 'revoked'}), 200);
      }
      if (return403) {
        return http.Response(jsonEncode({'detail': 'Consent revoked'}), 403);
      }
      if (req.url.path.endsWith('/consents')) {
        return http.Response(
          jsonEncode([
            {
              'id': 'con-1',
              'provider_id': 'demo_synthetic',
              'purpose': 'Behavioural anomaly baseline',
              'status': revoked ? 'revoked' : 'active',
            }
          ]),
          200,
        );
      }
      if (req.url.path.endsWith('/connections')) {
        return http.Response(
          jsonEncode([
            {
              'id': 'conn-1',
              'provider_id': 'demo_synthetic',
              'display_name': 'Demo Bank India',
              'status': 'active',
              'freshness_status': 'fresh',
            }
          ]),
          200,
        );
      }
      if (req.url.path.endsWith('/connections/providers')) {
        return http.Response(jsonEncode([]), 200);
      }
      return http.Response(jsonEncode([]), 200);
    });

    final auth = AuthController(
      api: ArthaApiClient(baseUrl: 'http://localhost:8000/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
    );
    await auth.login('cust@artha.in', 'CustPass!123');

    await tester.pumpWidget(MaterialApp(home: ConnectionsConsentsScreen(auth: auth)));
    await tester.pumpAndSettle();

    expect(find.text('Behavioural anomaly baseline'), findsOneWidget);
    expect(find.text('Demo Bank India'), findsOneWidget);
    expect(find.text('ACTIVE'), findsNWidgets(2));

    // Tap Revoke -> must show confirmation dialog first
    await tester.tap(find.text('Revoke'));
    await tester.pumpAndSettle();
    expect(find.text('Revoke Data Consent'), findsOneWidget);
    expect(revoked, isFalse);

    await tester.tap(find.text('Revoke Consent'));
    await tester.pumpAndSettle();
    expect(revoked, isTrue);
    expect(find.text('REVOKED'), findsOneWidget);

    // Simulate 403 Consent Revoked response on refresh
    return403 = true;
    await tester.tap(find.byTooltip('Refresh'));
    await tester.pumpAndSettle();
    expect(find.text('Consent Revoked / Access Restricted (403)'), findsOneWidget);
  });
}
