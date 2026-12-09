# Evict+Spec+Time on RISC-V 論文整理與復現指南

Dec 3, 2026 · @Hsiaoyin

## 一句話總結與論文基本資料

這篇論文把原本只在 x86 上驗證過的 Evict+Spec+Time 快取時序攻擊，第一次移植到 RISC-V，並用 gem5 模擬器做出前所未有的微架構層級分析，成功從 AES T-table 實作中還原金鑰。

| 項目 | 內容 |
| --- | --- |
| 標題 | Evict+Spec+Time on RISC-V: Gem5-Based Implementation and Microarchitectural Analysis |
| 作者 | Mahreen Khan, Maria Mushtaq, Renaud Pacalet, Ludovic Apvrille |
| 單位 | Télécom Paris, Institut Polytechnique de Paris（法國） |
| 發表 | 2025 年第 28 屆 Euromicro Digital System Design 研討會（DSD 2025），義大利 Salerno |
| DOI | [10.1109/DSD67783.2025.00045](https://doi.org/10.1109/DSD67783.2025.00045) |
| 公開版 | [HAL hal-05176064](https://hal-lirmm.ccsd.cnrs.fr/COMELEC/hal-05176064v1)（作者自存 PDF） |
| 資助 | 法國 BPI X7PQC 計畫 |
| 頁數 | 8 頁，兩欄 IEEE 格式 |

這是一篇「移植 + 分析」型的論文，不是提出全新攻擊：攻擊本體來自 Cheng 等人 2024 年的 TCHES 論文，本文的新貢獻是「在 RISC-V 上做出來」加上「用模擬器看清楚裡面發生了什麼」。

## 這篇論文在做什麼

**核心問題**：RISC-V 的效能最佳化（亂序執行、推測執行、多層快取）會不會像 x86／ARM 一樣帶來快取時序側通道弱點？過去 RISC-V 在這方面研究很少，作者想用一個可控、可觀測的環境把答案做出來並看清機制。

**三個主要貢獻**：

1. 第一個 RISC-V 版 Evict+Spec+Time 實作，用非特權的 `cbo.flush` 指令（Zicbom 擴充）做快取行驅逐。作者特別聲明攻擊不綁死這條指令，任何能可靠驅逐快取行的手段都可替代。
2. 驗證弱點：成功還原 AES-128 T-table 金鑰，證明攻擊在 RISC-V 上可行。
3. 用 gem5 週期級模擬做出第一份細緻的微架構行為分析（快取、ROB、分支誤測、IQ/LQ 等）。

**攻擊三步驟（對應論文 Fig. 1）**：

1. **Evict（驅逐）**：用 `cbo.flush` 把鎖定的目標快取行趕出快取，讓受害者下次存取必定 miss。
2. **Spec（推測／製造競爭）**：故意用亂序與推測執行灌爆微架構資源（reorder buffer、reservation station），讓處理器無法用亂序把 cache-miss 的延遲藏起來。
3. **Time（計時）**：用 `rdcycle` 量受害者（AES 解密）執行週期。快＝miss 在早期就被解掉或沒 miss；慢＝miss 拖到後段管線，代表目標快取行真的被存取到。

**關鍵實驗結果**：Evict+Spec+Time 比傳統 Evict+Time 省 10 倍密文——還原金鑰只要約 500 筆輸入，Evict+Time 要約 5000 筆（論文 Fig. 4、Fig. 5）。微架構分析顯示攻擊期間 L1 D-cache miss +63.5%、L1 I-cache miss +260%、ROB 滿載事件暴增約 2780 倍、分支誤測 +285%、IQ 滿載 +5773%，印證「資源耗盡 → 無法遮蔽 miss 延遲 → 時序差被放大」這條因果鏈。

## 需要先懂的相關知識

要讀懂並復現這篇論文，建議先把這幾塊基礎理清楚。

**1. 快取與快取側通道基礎**

- 快取命中（hit）與失節（miss）的延遲差異；快取行（cache line，本文 64 bytes）、組關聯度（associativity）、替換策略。
- 兩種經典手法：Evict+Time（Osvik 等 2006）與 Flush+Reload（Yarom & Falkner 2014）的差別。Evict+Time 量的是「整段受害者執行時間」，不需要共享記憶體。

**2. 亂序與推測執行**

- Reorder Buffer（ROB）、reservation station、load/store queue、instruction queue 的角色。
- 為什麼亂序執行能「藏」cache-miss 延遲：當後續指令可以超前執行時，miss 的成本被重疊掉；把這些資源灌滿，藏延遲的能力就下降，時序差被放大。這是 Evict+Spec+Time 比 Evict+Time 強的關鍵。
- Spectre（Kocher 等）與 Meltdown 的基本概念作為背景。

**3. AES T-table 受害者**

- AES 輪內的 SubBytes/MixColumns 如何被預先算好的 T-table（查表）取代；每個 256 項的 T-table 跨 16 個快取行，觀察一個快取行泄漏 log₂(16) = 4 bits。
- 為什麼查表位址跟金鑰和明文相關，造成資料相關的記憶體存取模式（data-dependent memory access）。
- 還原原理：監控第一輪 cache line 0，用密文 MSB XOR 快取行索引推出金鑰 byte 的 MSB；未被存取機率約 (15/16)^40 ≈ 7.6%（AES-128 十輪、每輪四次存取）。

**4. RISC-V 與 Zicbom**

- `cbo.flush`（以及 cbo.clean / cbo.inval）屬於已批准的 [RISC-V CBO / Zicbom 擴充](https://docs.riscv.org/reference/isa/unpriv/cmo.html)，flush ＝ clean 再 invalidate。
- RV64GC 的含義；為什麼編譯要加 `_zicbom`；`rdcycle` 計時器。

**5. gem5 模擬器**

- SE（syscall emulation）vs FS（full-system）模式差別；為何本文用 FS。
- CPU 模型：AtomicSimpleCPU（功能）、TimingSimpleCPU（在序、有時序）、**O3CPU**（亂序、有推測——攻擊必須用這個）。
- gem5 用 Python 腳本設定 ISA / CPU / 記憶體階層；如何讀 stats.txt。

## 使用的工具與手法明細

**工具鏈**：RISC-V GNU toolchain（交叉編譯）+ Linux 映像 + gem5 full-system 模式 + Python 做統計相關分析。工作流程（論文 Fig. 3）：準備磁碟映像 → 開機啟動 kernel → 跑攻擊模擬 → 分析微架構元件。

**gem5 設定（論文 Table I）**

| 參數 | 值 |
| --- | --- |
| ISA | RISC-V |
| CPU 模型 | O3CPU（亂序） |
| L1 I/D-Cache | 各 32KB（分離） |
| L2 Cache | 256KB（共享） |
| Kernel | riscv-bootloader-vmlinux-5.10 |
| 快取行大小 | 64 bytes |

這個快取配置対齊 SiFive U54-MC 等嵌入式 RISC-V 核，讓快取競爭行為貼近真實硬體。

**編譯與建置**

- 用 `-march=rv64gc_zicbom` 編譯攻擊 binary，啟用 CBO 快取管理指令。
- 把攻擊 binary 放進修改過的 Linux 映像。
- 必須用 O3CPU：TimingSimpleCPU 是在序、沒推測，無法製造 ROB/reservation station 競爭，攻擊就不成立。

**攻擊執行流程（每筆密文重複）**

1. 用 `cbo.flush` 將目標快取行（line 0）趕出。
2. 用 O3CPU 跑一次 AES 解密。
3. 用 `rdcycle` 記錄執行週期數。
4. 低於（系統相關）門檻的快速執行 → 第一輪 line 0 沒被存取。
5. 金鑰 byte MSB = 密文 MSB XOR 監控快取行索引；四個 T-table 都跑一遍。

**分析方法**

- 金鑰還原用 Pearson 相關係數（論文 Fig. 4、5 的 Y 軸）對每個猜測做統計關聯，横軸是密文數量。
- 微架構分析比較 benign（無攻擊）vs attack 兩種情境下 gem5 stats：L1/L2 miss、L2 tag access、ROB full/read/write、分支誤測、squashed instructions、IQ full、memory order violation、LQ full。

**論文報告的關鍵數字（benign → attack）**

| 指標 | Benign | Attack | 變化 |
| --- | --- | --- | --- |
| L1 D-cache miss | 19.4M | 31.7M | +63.5% |
| L1 I-cache miss | 3.2M | 11.7M | +260% |
| L2 miss | 6.0M | 7.9M | +32% |
| L2 tag access | 413.6M | 749.8M | +81% |
| ROB full events | 97.5K | 2.8M | 約 2780× |
| ROB reads | 609M | 7.2B | +1082% |
| ROB writes | 581.6M | 11.2B | +1818% |
| 分支誤測 | 2.7M | 10.2M | +285% |
| Squashed instr. | 890K | 9.4M | +960% |
| IQ full events | 3.4M | 202.2M | +5773% |
| Memory order viol. | 220.7K | 3.7M | +1595% |
| LQ full events | 2.6M | 60.6M | +2255% |

**AI 使用（作業要求）**：論文本身沒詳述用 AI 做哪一步；你自己的報告要補上「讓 AI 建議一個控制實驗或被感受假設，再用 gem5 stats 驗證」這部分。

## 復現時要自己補的地方

這是一篇 8 頁的會議論文，很多實作細節沒寫清楚，而且目前找不到作者公開程式碼。下面是復現時最可能卡關、要自己決定的地方。

- **gem5 是否支援 `cbo.flush`**：這是最大的未知數。gem5對 RISC-V Zicbom / CBO 的支援並不完整，很可能要自己改 decoder。論文已經聲明「任何可靠驅逐快取行的手段都可替代」——如果 `cbo.flush` 在你的 gem5 版本跑不起來，可改用 eviction set（故意存取同套的地址把目標擠出）或其他 flush 機制。
- **時序門檻（threshold）如何設定**：論文只說「系統相關門檻」，沒給具體值。你要自己先跑 hit/miss 直方圖找分界點。
- **被害者 AES T-table 程式來源**：用哪個實作（OpenSSL 舊版 T-table、mbedTLS、或自寫）沒說。建議用可控的 Bernstein 風格 T-table 實作，句的是「有 data-dependent 查表」。
- **「製造競爭」的具體 gadget**：論文說用亂序推測灌滿 ROB，但沒給那段程式的具體內容。這是與 Evict+Time 的關鍵差別，要參考 Cheng 等 2024 原始論文的 contention gadget。
- **500 vs 5000 密文的實驗條件**：這個 10× 改善是在什麼雜訊設定下量的，論文沒說清楚。你的 extend 實驗（作業第 3 項）可以就是變這個條件。
- **渫測器解析度 / 計時器**：FS 模式下 `rdcycle` 的行為、是否需要特權。
- **benign 與 attack 的對照設定**：兩者如何「可比較」（相同 kernel、相同 workload），是實驗嚴謹性的重點。

> 實務建議：先從 Ayoub & Maurice 的 gem5 Spectre 復現專案（有公開程式）學「怎麼在 gem5 裡正確量時序」，再把這個框架套到 AES T-table + cbo.flush。

## 相關論文清單與程式碼

按「在你報告裡的角色」分組。作業要求至少三篇，核心三篇是 \[1\]\[7\]\[11\]。

**A. 被移植的原始攻擊（最核心）**

| 論文 | 重點 | 程式碼 |
| --- | --- | --- |
| \[1\] Cheng 等, 「Evict+Spec+Time」, [TCHES 2024(3):224–248](https://tches.iacr.org/index.php/TCHES/article/view/11676) / [eprint 2024/149](https://eprint.iacr.org/2024/149) | x86 原版；S-box 實作僅 14,815 次解密即還原金鑰 | [github.com/0xADE1A1DE/Evict-Spec-Time](https://github.com/0xADE1A1DE/Evict-Spec-Time)（需 Mastik + AssemblyLine） |

**B. 其他團隊在 gem5 RISC-V 上的 Evict+Spec+Time（交叉印證）**

| 論文 | 重點 |
| --- | --- |
| RAVEN: A Virtual Platform for RISC-V Microarchitectural Security, 2025 | gem5 平台，實作 Spectre / Evict+Time / Evict+Spec+Time / Flush+Fault / GhostRace + ML 偵測 |

**C. gem5 復現方法學（實務骨幹，有程式）**

| 論文 | 重點 | 程式碼 |
| --- | --- | --- |
| \[3\] Ayoub & Maurice, 「Reproducing Spectre Attack with gem5: How To Do It Right?」, EuroSec 2021 | 在 gem5 裡正確量時序的方法論 | [pierreay.github.io/reproduce-spectre-gem5](https://pierreay.github.io/reproduce-spectre-gem5/) |

**D. 同作者群的姊妹作（同一套 gem5 RISC-V 方法）**

| 論文 | 出處 |
| --- | --- |
| Khan 等, 「Assessing Security RISC: Flush+Fault on RISC-V Using gem5」 | [SECRYPT 2025, pp. 607–612](https://www.scitepress.org/PublishedPapers/2025/135188) |
| Khan 等, 「Evaluating KASLR Break on RISC-V Using gem5」 | [EICC 2025, Springer](https://researchportal.ip-paris.fr/en/publications/evaluating-kaslr-break-onrisc-v-using-gem5-microarchitectural-sid/) |
| Khan 等, 「Side-Channel Attack Detection Using gem5 and Machine Learning」 | IOLTS 2025 |

**E. RISC-V 硬體攻擊面（背景）**

| 論文 | 重點 | 程式碼 |
| --- | --- | --- |
| \[5\] Gerlach 等, 「A Security RISC」, [IEEE S&P 2023](https://misc0110.net/web/files/riscv_attacks_sp23.pdf) | 提出 Cache+Time（Evict+Time 的 RISC-V 對應物）、Flush+Fault、CycleDrift，實機 C906/U74 | [github.com/cispa/Security-RISC](https://github.com/cispa/Security-RISC) |

**F. 基礎（攻擊 + 被害者 + 推測）**

| 論文 | 角色 |
| --- | --- |
| \[13\] Osvik, Shamir, Tromer, 「Cache Attacks and Countermeasures: the Case of AES」, CT-RSA 2006 | Evict+Time 起源 |
| Bernstein, 「Cache-timing attacks on AES」, 2005 | AES T-table 被害者 |
| \[7\] Kocher 等, 「Spectre Attacks」, IEEE S&P 2019 / CACM 2020 | 亂序／推測基礎 |
| \[16\] Yarom & Falkner, 「Flush+Reload」, USENIX Security 2014 | 共享快取攻擊基準 |

**選配（偵測／緩解角度，給 Extend 用）**

| 論文 | 角色 |
| --- | --- |
| DRsam, [arXiv 2510.18612](https://arxiv.org/pdf/2510.18612), 2025 | RISC-V Flush+Fault 偵測 |
| Gonzalez 等, 「Replicating and Mitigating Spectre on Open-Source RISC-V」, CARRV 2019 | BOOM 上的 Spectre 緩解 |

## 對應課程作業四項要求的建議

你的課程專題選的是「Software-based microarchitectural attack」選項，四個子要求可以這樣對應：

1. **重現一個已發表結果**：在 gem5 full-system RISC-V + O3CPU 上跑 Evict+Spec+Time，用已知測試金鑰跨多次 trial 量還原成功率。所測的 claim：「Evict+Spec+Time 能在 RISC-V 上從 AES T-table 還原金鑰位元，且比 Evict+Time 省約 10× 密文」。
2. **實作並評估一個緩解**：最直接的是關掉或限制推測（比較 O3CPU vs TimingSimpleCPU，或調 ROB / IQ 大小），量有無緩解下的攻擊成功率。軟體側可試 constant-time / 預載打亂的 AES。
3. **延伸實驗（改一個條件）**：最套論文的是變「密文數量」（500 vs 5000 中間取點，畫成功率曲線），或變 `rdcycle` 計時器解析度、快取大小、ROB 深度，解釋對成功率的影響。
4. **現場展示**：簡報時展示從 timing 推出測試金鑰的過程 + 緩解結果。gem5 跑得慢，建議預錄或先跑好存 stats。

**平台可行性**：gem5 可以直接在 M1 Mac（ARM）上建置並模擬 RISC-V，不需要 x86 機器或 FPGA，這是選這個題目的主要優勢。唯一要確認的是你要用的 gem5 版本對 `cbo.flush` / Zicbom 的支援程度（見上一節）。

**建議的下一步**：先把 Cheng 2024 原版論文和 Ayoub & Maurice 的 gem5 方法論讀營，再決定是從零實作、還是先試 RAVEN 平台（如果有釋出）省下搭環境的時間。
