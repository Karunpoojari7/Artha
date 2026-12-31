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

  test('startup restoreSession hydrates access token or clears revoked storage', () async {
    bool rejectRefresh = false;
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/refresh')) {
        if (rejectRefresh) {
          return http.Response(jsonEncode({'detail': 'Revoked'}), 401);
        }
        return http.Response(
          jsonEncode({'access_token': 'acc-restored', 'refresh_token': 'ref-rotated'}),
          200,
        );
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({'id': 'u-1', 'email': 'a@artha.in', 'role': 'customer', 'status': 'active'}),
          200,
        );
      }
      return http.Response(jsonEncode({'ok': true}), 200);
    });

    final store = InMemoryTokenStore();
    await store.writeTokens(accessToken: 'stale-acc', refreshToken: 'ref-initial');
    final api = ArthaApiClient(baseUrl: 'http://localhost:8000/v1', httpClient: mockHttp);
    final auth = AuthController(api: api, tokenStore: store);

    final ok = await auth.restoreSession();
    expect(ok, isTrue);
    expect(auth.isAuthenticated, isTrue);
    expect(auth.accessToken, 'acc-restored');
    expect(await store.readRefreshToken(), 'ref-rotated');

    // Now test revoked refresh token on startup clears storage cleanly.
    rejectRefresh = true;
    final auth2 = AuthController(api: api, tokenStore: store);
    final ok2 = await auth2.restoreSession();
    expect(ok2, isFalse);
    expect(auth2.isAuthenticated, isFalse);
    expect(await store.readRefreshToken(), isNull);

    // Temporary 504/network failure must NOT clear the stored refresh token.
    await store.writeTokens(accessToken: 'stale', refreshToken: 'ref-keep');
    final timeoutApi = ArthaApiClient(
      baseUrl: 'http://localhost:8000/v1',
      httpClient: MockClient((_) async => http.Response(jsonEncode({'detail': 'Timeout'}), 504)),
    );
    final auth3 = AuthController(api: timeoutApi, tokenStore: store);
    final ok3 = await auth3.restoreSession();
    expect(ok3, isFalse);
    expect(auth3.restoreError, isNotNull);
    expect(await store.readRefreshToken(), 'ref-keep');
  });

  test('active sessions list and remote revoke trigger refresh on 401', () async {
    int refreshCalls = 0;
    String? deletedSessionId;
    final mockHttp = MockClient((req) async {
      if (req.url.path.endsWith('/auth/mobile/refresh')) {
        refreshCalls += 1;
        return http.Response(
          jsonEncode({'access_token': 'acc-new', 'refresh_token': 'ref-new'}),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/sessions') && req.method == 'GET') {
        if (req.headers['Authorization'] == 'Bearer acc-expired') {
          return http.Response(jsonEncode({'detail': 'Expired'}), 401);
        }
        return http.Response(
          jsonEncode([
            {'id': 'sess-1', 'token_family_id': 'fam-1', 'revoked_at': null}
          ]),
          200,
        );
      }
      if (req.url.path.endsWith('/auth/sessions/sess-1') && req.method == 'DELETE') {
        deletedSessionId = 'sess-1';
        return http.Response(jsonEncode({'revoked_count': 1}), 200);
      }
      if (req.url.path.endsWith('/users/me')) {
        return http.Response(
          jsonEncode({'id': 'u-1', 'email': 'a@artha.in', 'role': 'customer', 'status': 'active'}),
          200,
        );
      }
      return http.Response(jsonEncode({'ok': true}), 200);
    });

    final store = InMemoryTokenStore();
    await store.writeTokens(accessToken: 'acc-expired', refreshToken: 'ref-1');
    final api = ArthaApiClient(baseUrl: 'http://localhost:8000/v1', httpClient: mockHttp);
    final auth = AuthController(api: api, tokenStore: store);

    final sessions = await auth.listSessions();
    expect(sessions.length, 1);
    expect(sessions.first['id'], 'sess-1');
    expect(refreshCalls, 0); // _accessToken was null, so no retry needed; test explicit 401 with token:

    await auth.restoreSession();
    expect(refreshCalls, 1);
    final res = await api.request('/auth/sessions', token: 'acc-expired');
    expect((res as List).length, 1);
    expect(refreshCalls, 2);

    await auth.revokeSession('sess-1');
    expect(deletedSessionId, 'sess-1');
  });
}
