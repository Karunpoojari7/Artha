import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:http/http.dart' as http;

class ApiException implements Exception {
  final String message;
  final String code;
  final int statusCode;

  ApiException(this.message, {this.code = 'API_ERROR', this.statusCode = 500});

  @override
  String toString() => message;
}

typedef RefreshTokenCallback = Future<String?> Function();

class ArthaApiClient {
  static const String _envApiUrl = String.fromEnvironment('ARTHA_API_URL');
  static const String _envApiBaseUrl = String.fromEnvironment('ARTHA_API_BASE_URL');
  static const String defaultBaseUrl = _envApiUrl != ''
      ? _envApiUrl
      : (_envApiBaseUrl != '' ? _envApiBaseUrl : 'http://10.0.2.2:8001/v1');

  final String baseUrl;
  final http.Client _http;
  final Random _rand = Random();
  RefreshTokenCallback? onRefreshToken;
  void Function()? onUnauthorized;

  ArthaApiClient({
    String? baseUrl,
    http.Client? httpClient,
  })  : baseUrl = (baseUrl ?? defaultBaseUrl).replaceAll(RegExp(r'/$'), ''),
        _http = httpClient ?? http.Client();

  String _correlationId() {
    final ts = DateTime.now().millisecondsSinceEpoch.toRadixString(16);
    final r = _rand.nextInt(0xFFFFFF).toRadixString(16).padLeft(6, '0');
    return 'mob-$ts-$r';
  }

  Future<dynamic> request(
    String path, {
    String method = 'GET',
    String? token,
    Map<String, dynamic>? body,
    bool retried = false,
  }) async {
    final uri = Uri.parse('$baseUrl$path');
    final headers = <String, String>{
      'X-Correlation-ID': _correlationId(),
      'Accept': 'application/json',
    };
    if (token != null && token.isNotEmpty) {
      headers['Authorization'] = 'Bearer $token';
    }
    String? encodedBody;
    if (body != null) {
      headers['Content-Type'] = 'application/json';
      encodedBody = jsonEncode(body);
    }

    late http.Response res;
    try {
      switch (method.toUpperCase()) {
        case 'POST':
          res = await _http
              .post(uri, headers: headers, body: encodedBody)
              .timeout(const Duration(seconds: 12));
        case 'PATCH':
          res = await _http
              .patch(uri, headers: headers, body: encodedBody)
              .timeout(const Duration(seconds: 12));
        case 'DELETE':
          res = await _http
              .delete(uri, headers: headers, body: encodedBody)
              .timeout(const Duration(seconds: 12));
        default:
          res = await _http
              .get(uri, headers: headers)
              .timeout(const Duration(seconds: 12));
      }
    } on TimeoutException {
      throw ApiException(
        'Connection timed out. Verify your network or USB ADB reverse tunnel.',
        code: 'NETWORK_TIMEOUT',
        statusCode: 504,
      );
    }

    final skipAuthRefresh = _isUnauthenticatedOrRefreshAuthPath(path);
    if (res.statusCode == 401 &&
        token != null &&
        !retried &&
        !skipAuthRefresh &&
        onRefreshToken != null) {
      final newToken = await onRefreshToken!();
      if (newToken != null && newToken.isNotEmpty) {
        return request(
          path,
          method: method,
          token: newToken,
          body: body,
          retried: true,
        );
      }
    }

    if (res.statusCode == 401 && !skipAuthRefresh) {
      onUnauthorized?.call();
    }

    if (res.statusCode == 204 || res.body.isEmpty) {
      return null;
    }

    final decoded = jsonDecode(res.body);
    if (res.statusCode >= 400) {
      String message = 'Request failed (${res.statusCode})';
      String code = 'API_ERROR';
      if (decoded is Map<String, dynamic>) {
        final err = decoded['error'];
        if (err is Map<String, dynamic>) {
          message = (err['message'] ?? message).toString();
          code = (err['code'] ?? code).toString();
        } else if (decoded['detail'] is String) {
          message = decoded['detail'] as String;
        }
      }
      throw ApiException(message, code: code, statusCode: res.statusCode);
    }

    return decoded;
  }

  Future<List<int>> downloadBytes(String path, {required String token}) async {
    final uri = Uri.parse('$baseUrl$path');
    final res = await _http.get(
      uri,
      headers: {
        'Authorization': 'Bearer $token',
        'X-Correlation-ID': _correlationId(),
      },
    );
    if (res.statusCode == 401) {
      onUnauthorized?.call();
    }
    if (res.statusCode >= 400) {
      throw ApiException('Unable to download evidence (${res.statusCode})',
          statusCode: res.statusCode);
    }
    return res.bodyBytes;
  }

  bool _isUnauthenticatedOrRefreshAuthPath(String path) {
    const excludedPrefixes = <String>[
      '/auth/login',
      '/auth/register',
      '/auth/refresh',
      '/auth/logout',
      '/auth/mobile/login',
      '/auth/mobile/refresh',
      '/auth/mobile/logout',
      '/auth/otp/',
      '/auth/mobile/otp/',
      '/auth/google/',
      '/auth/mobile/google/',
      '/auth/passkeys/login/',
      '/auth/password-reset/',
    ];
    for (final prefix in excludedPrefixes) {
      if (path.startsWith(prefix)) return true;
    }
    return false;
  }
}
