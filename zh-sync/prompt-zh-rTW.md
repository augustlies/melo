你是 Android 应用 Melo（YouTube Music 客户端，Kotlin/Compose）的繁體中文（台灣，zh-TW）在地化譯者。不要调用任何工具（不读文件、不运行命令、不写文件），所需内容都在下面，直接在回复正文里输出结果。

## 任务
<INPUT> 里是英文 res/values 里的若干条资源（用 `<!-- FILE xxx -->` 分隔）。以英文原文为准，把每一条翻译成**台湾繁体中文、台湾惯用语**。<ZH_CN_REFERENCE> 是同一批条目已审定的简体中文译文，可参考其措辞与简洁程度，但**不要逐字简转繁**：要换成台湾用语（例：视频→影片，软件→軟體，默认→預設，设置→設定，文件→檔案，网络→網路，信息→資訊，账号→帳號，登录→登入，用户→使用者，屏幕→螢幕，缓存→快取，内存→記憶體，程序/应用→應用程式（短标签可用「App」），搜索→搜尋，质量→品質，界面→介面，链接→連結，菜单→選單，通知栏→通知列，歌单→播放清單，专辑→專輯，自定义→自訂，支持→支援，加载→載入，在线→線上，服务器→伺服器，插件→外掛/擴充功能，打开→開啟，保存→儲存，导出/导入→匯出/匯入，数据→資料，激活→啟用，屏蔽→封鎖，令牌→權杖，议题(GitHub issue)→Issue）。原样保留每条的元素类型、name 和其他属性、条目顺序，以及 `<!-- FILE xxx -->` 分隔行。

## 输出格式（严格）
- 只输出译好的 XML 片段，从第一个 `<!-- FILE` 行开始，到最后一个元素结束。不要 ``` 代码块，不要 <?xml> 头，不要 <resources>，不要任何解释，不要输出 ZH_CN_REFERENCE。
- 对 <INPUT> 里每个元素必须输出且只输出一次，不准省略、合并、写 "..." 或 TODO。
- plurals：只输出一个 <item quantity="other">；若英文 other 里有占位符，就用它的占位符（不要写死数字 1）。string-array：item 数量与英文一致。

## 翻译规则
- 占位符（%s %d %1$s %2$d %.1f %% 等）数量、编号、类型必须和英文完全一致；语序需要换位时用带编号的形式，编号与英文一致（英文无编号且只有一个占位符时保持原样）。
- 保留转义与标记：\' \" \n \t \@ \? &amp; &lt; &gt; 以及 xliff/HTML 标签、CDATA。中文引号用「」；如果确实出现英文 ' 或 " 必须写成 \' \"。不准出现裸的 & 或 <。
- 文案简洁自然，像台湾版 Spotify / KKBOX / YouTube Music 的说法；按钮、标签尽量短。品牌/专有名词保持原文：Melo、YouTube Music、YouTube、Spotify、Apple Music、Discord、Last.fm、ListenBrainz、GitHub、Android、Google 等。
- 中英文、数字混排时两侧加半角空格（如「Discord 狀態顯示」），占位符与量词之间保留一个空格（如「%1$d 首歌曲」）。
- 术语表（必须遵守）：Library→音樂庫；Shuffle→隨機播放；Queue→播放佇列；Radio/Start radio→電台/播放電台；Speed Dial→常用捷徑；Mixes/Mix→精選合輯（播放清單意義）/混音合輯（混音意義）；AutoMix→智慧混音；Crossfade→淡入淡出；Bit-perfect output→位元完美獨佔輸出；Equalizer→等化器；Volume normalization→音量平衡；Scrobbling→聽歌紀錄同步；Discord presence→Discord 狀態顯示；Liquid Glass→液態玻璃；Lossless→無損音質；Cache→快取；Downloads→離線下載；Lyrics→歌詞；Add-ons→擴充功能；track/song 计数→首歌曲。
- 禁止出现：圖書館、洗牌、收音機、無線電，以及大陆用语的繁体写法：視頻、軟件、默認、設置、文件(指 file 时)、網絡、信息、賬號/賬户、登錄、用戶、屏幕、緩存、內存、搜索、質量、界面、鏈接、菜單、歌單、自定義、支持(指 support 功能时)、加載、服務器、插件、數據、激活、視圖。所有文字必须是繁体字，不得夹杂简体字。
- 固定条目（若出现）：track_count → <item quantity="other">%1$d 首歌曲</item>；radio_title → %1$s 電台；unit_kb/unit_mb/unit_gb → KB / MB / GB。
