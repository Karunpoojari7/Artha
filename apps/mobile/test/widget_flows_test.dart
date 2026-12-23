import 'dart:convert';

import 'package:artha_mobile/core/api_client.dart';
import 'package:artha_mobile/core/auth_controller.dart';
import 'package:artha_mobile/core/secure_storage.dart';
import 'package:artha_mobile/main.dart';
import 'package:artha_mobile/screens/alerts_screen.dart';
import 'package:artha_mobile/screens/cases_screen.dart';
import 'package:material_ui/material_ui.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  testWidgets('unauthenticated user sees LoginScreen and can sign in to Dashboard', (tester) async {
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/login')) {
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
      api: ArthaApiClient(baseUrl: 'http://localhost:8000/v1', httpClient: mockHttp),
      tokenStore: InMemoryTokenStore(),
    );

    await tester.pumpWidget(ArthaMobileApp(auth: auth));
    expect(find.text('ARTHA Analyst Mobile'), findsOneWidget);

    await tester.enterText(find.byType(TextField).at(0), 'analyst@artha.in');
    await tester.enterText(find.byType(TextField).at(1), 'SecurePass!123');
    await tester.tap(find.text('Sign in with ARTHA GUARD'));
    await tester.pumpAndSettle();

    expect(find.text('9'), findsOneWidget);
    expect(find.text('ARTHA INTEL Summary'), findsOneWidget);
  });

  testWidgets('customer role cannot see Escalate button on Alert detail', (tester) async {
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/login')) {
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
      if (req.url.path.endsWith('/auth/login')) {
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
}
