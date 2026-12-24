import 'dart:convert';

import 'package:artha_mobile/core/api_client.dart';
import 'package:artha_mobile/core/auth_controller.dart';
import 'package:artha_mobile/core/format.dart';
import 'package:artha_mobile/core/secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';

void main() {
  test('formatPaiseToInr converts integer paise accurately', () {
    expect(formatPaiseToInr(1250050), contains('12,500.50'));
    expect(formatPaiseToInr(100), contains('1.00'));
  });

  test('login, single-flight refresh rotation, and logout use SecureTokenStore', () async {
    int refreshCalls = 0;
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(
          jsonEncode({'access_token': 'acc-1', 'refresh_token': 'ref-1'}),
          200,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({
            'id': 'u-1',
            'email': 'analyst@artha.in',
            'role': 'analyst',
            'status': 'active',
          }),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/mobile/refresh')) {
        refreshCalls += 1;
        await Future<void>.delayed(const Duration(milliseconds: 20));
        return http.Response(
          jsonEncode({'access_token': 'acc-2', 'refresh_token': 'ref-2'}),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/mobile/logout')) {
        return http.Response('', 204);
      }
      if (req.headers['Authorization'] == 'Bearer acc-1') {
        return http.Response(jsonEncode({'detail': 'Expired'}), 401);
      }
      return http.Response(jsonEncode({'ok': true}), 200);
    });

    final store = InMemoryTokenStore();
    final api = ArthaApiClient(baseUrl: 'http://localhost:8000/v1', httpClient: mockHttp);
    final auth = AuthController(api: api, tokenStore: store);

    await auth.login('analyst@artha.in', 'Pass!123456');
    expect(auth.isAuthenticated, isTrue);
    expect(await store.readRefreshToken(), 'ref-1');

    // Concurrent 401 calls must coalesce into ONE /auth/refresh rotation
    final res = await Future.wait([
      api.request('/alerts', token: auth.accessToken),
      api.request('/cases', token: auth.accessToken),
    ]);
    expect(res.length, 2);
    expect(refreshCalls, 1);
    expect(await store.readRefreshToken(), 'ref-2');

    await auth.logout();
    expect(auth.isAuthenticated, isFalse);
    expect(await store.readAccessToken(), isNull);
  });

  test('failed refresh clears tokens and marks sessionExpired', () async {
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/login')) {
        return http.Response(
          jsonEncode({'access_token': 'acc-1', 'refresh_token': 'ref-1'}),
          200,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({'id': 'u-1', 'email': 'a@artha.in', 'role': 'analyst', 'status': 'active'}),
          200,
        );
      }
      return http.Response(jsonEncode({'detail': 'Revoked'}), 401);
    });

    final store = InMemoryTokenStore();
    final api = ArthaApiClient(baseUrl: 'http://localhost:8000/v1', httpClient: mockHttp);
    final auth = AuthController(api: api, tokenStore: store);

    await auth.login('a@artha.in', 'Pass!123456');
    await expectLater(api.request('/alerts', token: auth.accessToken), throwsA(isA<ApiException>()));
    expect(auth.isAuthenticated, isFalse);
    expect(auth.sessionExpired, isTrue);
    expect(await store.readRefreshToken(), isNull);
  });
}
