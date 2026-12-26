import 'dart:convert';
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';

import 'package:artha_mobile/core/api_client.dart';
import 'package:artha_mobile/core/auth_controller.dart';
import 'package:artha_mobile/core/secure_storage.dart';
import 'package:artha_mobile/core/theme.dart';
import 'package:artha_mobile/screens/customer_dashboard_screen.dart';
import 'package:artha_mobile/screens/scam_detector_screen.dart';
import 'package:artha_mobile/screens/scam_result_screen.dart';

Future<void> _captureWidget(
  WidgetTester tester,
  Widget widget,
  String filename,
) async {
  final key = GlobalKey();
  tester.view.physicalSize = const Size(390, 844);
  tester.view.devicePixelRatio = 1.0;

  await tester.pumpWidget(
    RepaintBoundary(
      key: key,
      child: MaterialApp(
        debugShowCheckedModeBanner: false,
        theme: buildArthaTheme(),
        home: widget,
      ),
    ),
  );
  await tester.pumpAndSettle();

  final boundary = key.currentContext!.findRenderObject() as RenderRepaintBoundary;
  await tester.runAsync(() async {
    final image = await boundary.toImage(pixelRatio: 1.0);
    final byteData = await image.toByteData(format: ui.ImageByteFormat.png);
    final bytes = byteData!.buffer.asUint8List();

    const outDir =
        'C:/Users/Karun Poojari/.gemini/antigravity/brain/19969c42-689b-454d-9b6f-98c9738aa0f4/scratch/screenshots';
    await Directory(outDir).create(recursive: true);
    await File('$outDir/$filename').writeAsBytes(bytes);
  });

  addTearDown(() {
    tester.view.resetPhysicalSize();
    tester.view.resetDevicePixelRatio();
  });
}

void main() {
  testWidgets('Render Model 1 Flutter screenshots', (tester) async {
    final mockClient = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(
          jsonEncode({'access_token': 'acc-1', 'refresh_token': 'ref-1'}),
          200,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({
            'id': 'u1',
            'display_name': 'Karun H G',
            'email': 'karun@artha.local',
            'role': 'customer',
            'status': 'active',
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/scam-analysis/history')) {
        return http.Response(
          jsonEncode({
            'items': [
              {
                'scan_id': 's1',
                'scan_type': 'message',
                'redacted_preview': 'KYC verification message',
                'risk_score': 87,
                'risk_level': 'high',
                'created_at': '2026-12-26T06:00:00Z',
              },
              {
                'scan_id': 's2',
                'scan_type': 'url',
                'normalized_host': 'offer-rewards.in',
                'risk_score': 78,
                'risk_level': 'high',
                'created_at': '2026-12-26T05:00:00Z',
              },
            ],
            'total': 2,
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/alerts') || req.url.path.endsWith('/notifications')) {
        return http.Response('[]', 200);
      }
      return http.Response('{}', 200);
    });

    final api = ArthaApiClient(baseUrl: 'http://127.0.0.1:8001/v1', httpClient: mockClient);
    final auth = AuthController(api: api, tokenStore: InMemoryTokenStore());
    await auth.login('karun@artha.local', 'StrongPass!123');

    await _captureWidget(tester, CustomerDashboardScreen(auth: auth), 'mobile_home.png');
    await _captureWidget(tester, ScamDetectorScreen(auth: auth), 'mobile_input.png');

    await _captureWidget(
      tester,
      ScamResultScreen(
        auth: auth,
        result: const {
          'scan_id': 'res-high',
          'risk_level': 'high',
          'risk_score': 87,
          'uncertainty_state': 'sufficient_evidence',
          'uncertainty_statement': 'Offline analysis only; absence of match does not guarantee safety.',
          'summary_explanation': 'This message shows multiple indicators commonly used in financial fraud.',
          'indicators': [
            {
              'code': 'URGENT_ACCOUNT_ACTION',
              'category': 'message_heuristic',
              'severity': 'high',
              'title': 'Urgent Account Action',
              'evidence': 'Creates pressure to act immediately.',
            },
            {
              'code': 'EXTERNAL_VERIFICATION_LINK',
              'category': 'url_lexical',
              'severity': 'high',
              'title': 'External Verification Link',
              'evidence': 'The link does not match the official bank domain pattern.',
            },
          ],
          'recommended_actions': [
            {
              'priority': 1,
              'action_code': 'DO_NOT_OPEN',
              'label': 'Do not open the link',
              'details': 'Verify through your bank official app or website.',
            }
          ],
        },
      ),
      'mobile_result_high.png',
    );

    await _captureWidget(
      tester,
      ScamResultScreen(
        auth: auth,
        result: const {
          'scan_id': 'res-med',
          'risk_level': 'medium',
          'risk_score': 48,
          'uncertainty_state': 'sufficient_evidence',
          'summary_explanation': 'Some suspicious delivery lure indicators were detected.',
          'indicators': [
            {
              'code': 'DELIVERY_LURE',
              'category': 'message_heuristic',
              'severity': 'medium',
              'title': 'Courier Delivery Urgency',
              'evidence': 'Mentions parcel hold fee.',
            },
          ],
          'recommended_actions': [
            {
              'priority': 1,
              'action_code': 'VERIFY_OFFICIAL',
              'label': 'Check official courier app',
              'details': 'Track directly via official website.',
            }
          ],
        },
      ),
      'mobile_result_medium.png',
    );

    await _captureWidget(
      tester,
      ScamResultScreen(
        auth: auth,
        result: const {
          'scan_id': 'res-inc',
          'risk_level': 'inconclusive',
          'risk_score': 12,
          'uncertainty_state': 'insufficient_evidence',
          'uncertainty_statement': 'Submitted text is short; negative result does not guarantee safety.',
          'summary_explanation': 'Insufficient evidence to confirm legitimacy or fraud.',
          'indicators': [],
          'recommended_actions': [
            {
              'priority': 1,
              'action_code': 'STAY_CAUTIOUS',
              'label': 'Verify independently',
              'details': 'Confirm sender identity via official channels.',
            }
          ],
        },
      ),
      'mobile_result_inconclusive.png',
    );
  });
}
