# Android 工程说明

原生 Android 应用：Kotlin + Jetpack Compose + Material 3，已在本机构建通过。

## 构建

```bash
cd android
./gradlew assembleDebug
```

产物：`app/build/outputs/apk/debug/app-debug.apk`（约 19 MB）。

本机环境：

- SDK：`C:\dev\android-sdk`（写入 `local.properties`）
- JDK：`C:\dev\idea\jbr`（JBR 21，写入 `gradle.properties`）
- Gradle wrapper 8.11.1，AGP 8.7.3，Kotlin 2.0.21，compileSdk 35，minSdk 26
- 首次构建需要联网下载依赖

## 后端地址

默认 `http://10.0.2.2:8000/`（安卓模拟器访问宿主机）。真机需要改成电脑的局域网 IP，并确保手机与电脑同一网络。

后端启动方式见根目录 README。

## 已实现

- 引导弹窗（非医疗诊断声明、同意后开始）
- 首页：睡眠、静息心率、步数、潮热四张卡片，标注数据来源（设备测量 / 手机估计 / 用户自报 / 模拟数据）
- 文字输入 + 系统语音识别（`RecognizerIntent`）
- 症状确认卡（可修改夜醒次数、潮热次数）
- 行动建议、拒绝后换选项、选择行动、完成状态、感受反馈
- 历史：7 天睡眠趋势与记录列表，可生成近 14 天就医摘要
- 我的：填充演示数据、Health Connect 授权与读取、删除全部数据
- 隐私：DataStore 仅保存 participantId、sessionId、apiBase；不保存真实姓名

## Health Connect

依赖 `androidx.health.connect:connect-client:1.1.0-alpha07`。

权限（AndroidManifest.xml）：

```xml
<uses-permission android:name="android.permission.health.READ_SLEEP"/>
<uses-permission android:name="android.permission.health.READ_HEART_RATE"/>
<uses-permission android:name="android.permission.health.READ_STEPS"/>
<uses-permission android:name="android.permission.health.READ_ACTIVE_CALORIES_BURNED"/>
```

读取流程在 `data/HealthRepository.kt`：

1. `HealthConnectClient.getOrCreate(context)`，不可用则提示并保留手动记录模式。
2. 申请读权限后读取当天 `SleepSessionRecord`、`HeartRateRecord`、`StepsRecord`、`ActiveCaloriesBurnedRecord`。
3. 检查 `metadata.dataOrigin.packageName`，优先 `com.mi.health`（小米运动健康）；其余归为手机估计。
4. 汇总成 `sleep_hours`、`resting_hr`、`steps`、`active_kcal`，提交到后端 `POST /api/v1/participants/{id}/health-summary`。
5. 无权限或无数据时不报错，界面提示“没有读到可用的健康数据”，仍可走手动记录。

说明：OPPO 国行健康 App 目前不接入 Health Connect；华为、小米的健康数据链路由系统 Health Connect 提供。没有手环时可用「我的 → 填充演示数据」。

## 未实现 / 限制

- 没有 Room 本地缓存（全部依赖后端，离线不可用）。
- 没有独立的多智能体页面，智能体逻辑全部在后端。
- 未在真机 / 模拟器上运行过（本机没有模拟器镜像），只验证了编译打包。
- 未做发布签名，`app-debug.apk` 仅用于演示。
