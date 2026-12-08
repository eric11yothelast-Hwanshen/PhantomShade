# 幻影 PhantomShade — ProGuard / R8 規則（R8 full mode 安全配置）

# 1. sherpa-onnx JNI 原生橋接類別（KeywordSpotter / Vad / OnlineStream 等不得混淆）
-keep class com.hwanshen.phantomshade.onnx.** { *; }
-keep class com.k2fsa.sherpa.onnx.** { *; }
-keepclasseswithmembernames class * {
    native <methods>;
}

# 2. Room 資料庫實體與實作類別
-keep class * extends androidx.room.RoomDatabase
-keep @androidx.room.Entity class * { *; }
-keep class com.hwanshen.phantomshade.data.** { *; }

# 3. 協議資料類別與跨殼擴充（保護反射 / 序列化欄位與成員）
-keepclassmembers class com.hwanshen.phantomshade.link.** { *; }
-keepclassmembers class com.hwanshen.phantomshade.voice.** { *; }
-keepattributes Signature, InnerClasses, EnclosingMethod, *Annotation*

# 4. AndroidX Security Crypto / Tink（EncryptedSharedPreferences）
-keep class com.google.crypto.tink.** { *; }
-dontwarn com.google.crypto.tink.**
-dontwarn org.joda.time.**

# 5. OkHttp / Okio（補充 consumer rules）
-dontwarn okhttp3.**
-dontwarn okio.**
-dontwarn javax.annotation.**
-dontwarn org.conscrypt.**
-dontwarn org.bouncycastle.**
-dontwarn org.openjsse.**

# 6. WorkManager Worker 類別（系統反射實例化）
-keep class * extends androidx.work.ListenableWorker {
    public <init>(android.content.Context, androidx.work.WorkerParameters);
}

# 7. Kotlin Coroutines
-keepnames class kotlinx.coroutines.internal.MainDispatcherFactory {}
-keepnames class kotlinx.coroutines.CoroutineExceptionHandler {}
-keepclassmembers class kotlinx.coroutines.** {
    volatile <fields>;
}

# 8. Shizuku AIDL & UserService (#67)
-keep class rikka.shizuku.** { *; }
-dontwarn rikka.shizuku.**
-keep class com.hwanshen.phantomshade.shizuku.** { *; }
-keep interface com.hwanshen.phantomshade.shizuku.IShizukuShellService { *; }
-keep class com.hwanshen.phantomshade.shizuku.IShizukuShellService$* { *; }

# 9. ViewModel & AI / Widget components (#69, #70, #104)
-keep class * extends androidx.lifecycle.ViewModel {
    public <init>(...);
}
-keep class * extends androidx.lifecycle.AndroidViewModel {
    public <init>(android.app.Application);
}
-keepclassmembers class com.hwanshen.phantomshade.ai.** { *; }

