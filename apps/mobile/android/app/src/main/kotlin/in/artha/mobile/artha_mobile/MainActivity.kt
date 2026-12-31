package `in`.artha.mobile.artha_mobile

import android.content.Intent
import android.net.Uri
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private val oauthChannelName = "in.artha.mobile/oauth"
    private var oauthChannel: MethodChannel? = null

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        val channel = MethodChannel(flutterEngine.dartExecutor.binaryMessenger, oauthChannelName)
        channel.setMethodCallHandler { call, result ->
            if (call.method == "launchUrl") {
                val url = call.arguments as? String
                if (url.isNullOrBlank()) {
                    result.error("INVALID_URL", "Authorization URL is empty.", null)
                    return@setMethodCallHandler
                }
                try {
                    val intent = Intent(Intent.ACTION_VIEW, Uri.parse(url))
                    intent.addCategory(Intent.CATEGORY_BROWSABLE)
                    intent.`package` = "com.android.chrome"
                    try {
                        startActivity(intent)
                    } catch (_: Exception) {
                        intent.`package` = null
                        startActivity(intent)
                    }
                    result.success(true)
                } catch (e: Exception) {
                    result.error("LAUNCH_FAILED", e.message, null)
                }
            } else {
                result.notImplemented()
            }
        }
        oauthChannel = channel
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        val data = intent.dataString
        if (!data.isNullOrBlank() && data.startsWith("in.artha.mobile://auth/google/callback")) {
            oauthChannel?.invokeMethod("onOAuthCallback", data)
        }
    }
}
