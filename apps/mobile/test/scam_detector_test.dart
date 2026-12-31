import 'dart:convert';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:artha_mobile/core/api_client.dart';
import 'package:artha_mobile/core/auth_controller.dart';
import 'package:artha_mobile/core/secure_storage.dart';
import 'package:artha_mobile/core/theme.dart';
import 'package:artha_mobile/screens/customer_dashboard_screen.dart';
import 'package:artha_mobile/screens/scam_detector_screen.dart';

void main() {
  testWidgets('ScamDetectorScreen uses /scam-analysis/*, shows uncertainty, history & feedback', (tester) async {
    final mockClient = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(
          jsonEncode({'access_token': 'acc-1', 'refresh_token': 'ref-1'}),
          200,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({'id': 'u1', 'email': 'u@artha.local', 'role': 'customer', 'status': 'active'}),
          200,
        );
      }
      if (req.url.path.endsWith('/scam-analysis/history')) {
        return http.Response(jsonEncode({'items': [], 'total': 0, 'limit': 10, 'offset': 0}), 200);
      }
      if (req.url.path.endsWith('/scam-analysis/url')) {
        return http.Response(
          jsonEncode({
            'scan_id': 'scan-mob-1',
            'scan_type': 'url',
            'risk_score': 86,
            'risk_level': 'critical',
            'confidence': 0.92,
            'uncertainty_state': 'sufficient_evidence',
            'uncertainty_statement': 'Offline analysis only; absence of match does not prove safety.',
            'scam_category': 'credential_phishing',
            'summary_explanation': 'High-risk phishing indicators detected.',
            'indicators': [
              {
                'code': 'BRAND_IMPERSONATION_DOMAIN',
                'title': "Potential 'SBI' brand impersonation",
                'evidence': 'Outside official domains',
              }
            ],
            'recommended_actions': [
              {
                'priority': 1,
                'action_code': 'DO_NOT_INTERACT',
                'label': 'Do not click links or share OTP',
                'details': 'Verify via official bank app.',
              }
            ],
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/scam-analysis/feedback')) {
        return http.Response(jsonEncode({'feedback_id': 'fb-1', 'scan_id': 'scan-mob-1', 'label': 'confirmed_scam'}), 201);
      }
      return http.Response('{}', 200);
    });

    final api = ArthaApiClient(baseUrl: 'http://127.0.0.1:8001/v1', httpClient: mockClient);
    final auth = AuthController(api: api, tokenStore: InMemoryTokenStore());
    await auth.login('u@artha.local', 'StrongPass!123');

    await tester.pumpWidget(MaterialApp(theme: buildArthaTheme(), home: ScamDetectorScreen(auth: auth)));
    await tester.pumpAndSettle();

    await tester.enterText(find.byType(TextField), 'https://sbi-kyc-update.example/login');
    await tester.tap(find.text('Run Scam Analysis'));
    await tester.pumpAndSettle();

    expect(find.text('CRITICAL RISK (86/100)'), findsOneWidget);
    expect(find.text("Potential 'SBI' brand impersonation"), findsOneWidget);
    expect(find.textContaining('Limitations: Offline analysis only'), findsOneWidget);

    await tester.ensureVisible(find.text('Confirm Scam'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Confirm Scam'));
    await tester.pumpAndSettle();
    expect(find.text('Feedback recorded (confirmed_scam)'), findsOneWidget);
  });

  testWidgets('CustomerDashboardScreen renders Model 1 Home, runs message scan and opens ScamResultScreen', (tester) async {
    final mockClient = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(
          jsonEncode({'access_token': 'acc-1', 'refresh_token': 'ref-1'}),
          200,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({'id': 'u1', 'email': 'u@artha.local', 'role': 'customer', 'status': 'active'}),
          200,
        );
      }
      if (req.url.path.endsWith('/scam-analysis/history')) {
        return http.Response(jsonEncode({'items': [], 'total': 0, 'limit': 10, 'offset': 0}), 200);
      }
      if (req.url.path.endsWith('/alerts') || req.url.path.endsWith('/notifications')) {
        return http.Response('[]', 200);
      }
      if (req.url.path.endsWith('/scam-analysis/message')) {
        return http.Response(
          jsonEncode({
            'scan_id': 'scan-home-1',
            'scan_type': 'message',
            'risk_score': 87,
            'risk_level': 'high',
            'confidence': 0.91,
            'uncertainty_state': 'sufficient_evidence',
            'uncertainty_statement': 'Offline analysis only.',
            'scam_category': 'kyc_phishing',
            'summary_explanation': 'This message shows multiple indicators commonly used in financial fraud.',
            'indicators': [
              {
                'code': 'URGENT_ACCOUNT_ACTION',
                'category': 'message_heuristic',
                'severity': 'high',
                'title': 'Urgent Account Action',
                'evidence': 'Creates pressure to act immediately.',
              }
            ],
            'recommended_actions': [
              {
                'priority': 1,
                'action_code': 'DO_NOT_OPEN',
                'label': 'Do not open the link',
                'details': 'Verify through your bank app.',
              }
            ],
          }),
          200,
        );
      }
      return http.Response('{}', 200);
    });

    final api = ArthaApiClient(baseUrl: 'http://127.0.0.1:8001/v1', httpClient: mockClient);
    final auth = AuthController(api: api, tokenStore: InMemoryTokenStore());
    await auth.login('u@artha.local', 'StrongPass!123');

    await tester.pumpWidget(MaterialApp(theme: buildArthaTheme(), home: CustomerDashboardScreen(auth: auth)));
    await tester.pumpAndSettle();

    expect(find.text('Transaction Intelligence'), findsOneWidget);
    await tester.scrollUntilVisible(
      find.text('Check for Potential Scam'),
      250,
      scrollable: find.byType(Scrollable).first,
    );
    await tester.pumpAndSettle();
    expect(find.text('Check for Potential Scam'), findsOneWidget);

    await tester.enterText(
      find.byType(TextField),
      'Your bank account will be blocked today. Complete KYC immediately.',
    );
    await tester.drag(find.byType(ListView).first, const Offset(0, -350));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Analyse Now  ->'));
    await tester.pumpAndSettle();

    expect(find.text('Scan Result'), findsOneWidget);
    expect(find.text('Potential Scam Detected'), findsOneWidget);
    expect(find.text('87'), findsOneWidget);
    expect(find.text('Urgent Account Action'), findsOneWidget);
    expect(find.text('Our Recommendation'), findsOneWidget);
  });
}
