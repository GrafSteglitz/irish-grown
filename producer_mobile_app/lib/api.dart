import 'package:dio/dio.dart';
import 'package:cookie_jar/cookie_jar.dart';
import 'package:dio_cookie_manager/dio_cookie_manager.dart';
import 'package:path_provider/path_provider.dart';

class ApiClient {
  static const _baseUrl = 'https://irishgrown.ie';

  late final Dio _dio;
  late final PersistCookieJar _jar;

  Future<void> init() async {
    final dir = await getApplicationDocumentsDirectory();
    _jar = PersistCookieJar(storage: FileStorage('${dir.path}/.cookies/'));
    _dio = Dio(BaseOptions(
      baseUrl: _baseUrl,
      connectTimeout: const Duration(seconds: 15),
      receiveTimeout: const Duration(seconds: 15),
      followRedirects: true,
      validateStatus: (s) => s != null && s < 600,
    ));
    _dio.interceptors.add(CookieManager(_jar));
  }

  // ── Auth ─────────────────────────────────────────────────────────────────

  Future<Map<String, dynamic>> login(String username, String password) async {
    try {
      final r = await _dio.post('/api/auth/producer/login',
          data: {'username': username, 'password': password});
      return (r.data as Map<String, dynamic>?) ?? {};
    } catch (e) {
      return {'status': 'error', 'message': e.toString()};
    }
  }

  Future<void> logout() async {
    try {
      await _dio.post('/api/auth/logout');
    } catch (_) {}
    await _jar.deleteAll();
  }

  Future<Map<String, dynamic>> me() async {
    try {
      final r = await _dio.get('/api/auth/me');
      return r.statusCode == 200
          ? (r.data as Map<String, dynamic>? ?? {})
          : {};
    } catch (_) {
      return {};
    }
  }

  // ── Producer data ────────────────────────────────────────────────────────

  Future<List<dynamic>> products() async {
    try {
      final r = await _dio.get('/api/producer/products');
      return r.statusCode == 200 ? (r.data as List<dynamic>? ?? []) : [];
    } catch (_) {
      return [];
    }
  }

  Future<Map<String, dynamic>> updateStock(String id, int stock) async {
    try {
      final r = await _dio.post('/api/products/update-stock',
          data: {'id': id, 'stock': stock});
      return (r.data as Map<String, dynamic>?) ?? {};
    } catch (e) {
      return {'status': 'error', 'message': e.toString()};
    }
  }

  Future<List<dynamic>> orders() async {
    try {
      final r = await _dio.get('/api/producer/orders');
      return r.statusCode == 200 ? (r.data as List<dynamic>? ?? []) : [];
    } catch (_) {
      return [];
    }
  }

  Future<List<dynamic>> transactions() async {
    try {
      final r = await _dio.get('/api/producer/transactions');
      return r.statusCode == 200 ? (r.data as List<dynamic>? ?? []) : [];
    } catch (_) {
      return [];
    }
  }
}
