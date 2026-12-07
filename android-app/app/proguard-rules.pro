# 幻影 PhantomShade — ProGuard/R8 規則
# sherpa-onnx JNI（未來導入 AAR 時保留 native 橋接類別）
-keep class com.hwanshen.phantomshade.onnx.** { *; }
# OkHttp
-dontwarn okhttp3.**
-dontwarn okio.**
