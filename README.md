# OP13_Kernel_Builder

Автоматизированный CI/CD-репозиторий для сборки кастомных ядер **Android 15 / 16 (Linux 6.6 GKI 2.0)** для смартфонов **OnePlus 13, OnePlus 13T и OnePlus 13s** на платформе **Snapdragon 8 Elite (`SM8750` / `sun`)**.

Репозиторий объединяет:
- актуальную базу конфигов, манифестов и оптимизационных патчей [**WildKernels/OnePlus_KernelSU_SUSFS**](https://github.com/WildKernels/OnePlus_KernelSU_SUSFS) + [**WildKernels/kernel_patches**](https://github.com/WildKernels/kernel_patches);
- фиксы совместимости и надёжности сборки [**sakfi/OP_KSUN_FS**](https://github.com/sakfi/OP_KSUN_FS);
- исправления из анализа реальных сборок (включая запекание сертификата менеджера FinaSU, условный фикс `scripts/kallsyms.c` и обновлённые `v2.4.0` фикс-патчи под актуальную ветку `dev` KernelSU-Next);
- проверенные SM8750-оптимизации для **игр, автономности и сети** с `--dry-run` защитой и автоматическим аудитом итогового `.config`.

---

## Поддерживаемые устройства и ревизии

| Устройство | Варианты / Конфиги | Версия OS | Ядро |
|:---|:---|:---:|:---:|
| **OnePlus 13** | `OP13-PJZ`, `OP13-CPH`, `OP13-CPH-6.6.56`, `OP13-6.6.30` | A15 (OOS/COS 15) | `6.6` |
| **OnePlus 13** | `OP13`, `OP13-6.6.89` | A16 (OOS/COS 16) | `6.6` |
| **OnePlus 13T** | `OP13T`, `OP13T-6.6.56` | A15 (OOS/COS 15) | `6.6` |
| **OnePlus 13T** | `OP13T`, `OP13T-6.6.89` | A16 (OOS/COS 16) | `6.6` |
| **OnePlus 13s** | `OP13S` | A15 (OOS/COS 15) | `6.6` |
| **OnePlus 13s** | `OP13S`, `OP13S-6.6.89` | A16 (OOS/COS 16) | `6.6` |

---

## Root и SUSFS (только Built-in, без LKM)

В репозитории полностью удалён режим LKM (`susfs_guard_lkm.ko`, `ksu_mode=lkm`). Оба варианта root работают **напрямую в ядре (`CONFIG_KSU=y` + встроенный SUSFS)**:

1. **FinaSU (`FINASU`, по умолчанию)** — [`LyraVoid/FinaSU`](https://github.com/LyraVoid/FinaSU):
   - Автоматически берётся последний релиз (или указанный тег/коммит в `ksu_options`).
   - Включён `CONFIG_KSU_HOOK_SUSFS_INLINE=y` (`CONFIG_KSU_HOOK_TRACEPOINT` отключён).
   - Скрипт [`scripts/bake_finasu_sig.py`](scripts/bake_finasu_sig.py) автоматически скачивает официальный APK релиза FinaSU, извлекает размер и SHA-256 сертификата подписи и запекает их в `KSU_EXPECTED_SIZE` / `KSU_EXPECTED_HASH` в `kernel/Kbuild`, чтобы менеджер `me.yuki.fina` гарантированно определял ядро.
2. **KernelSU Next (`KSUN`)** — [`KernelSU-Next/KernelSU-Next`](https://github.com/KernelSU-Next/KernelSU-Next):
   - Ветка `dev`, встроенный режим (`CONFIG_KSU=y`, `CONFIG_KSU_KPROBES_HOOK=n`) с полным наложением `10_enable_susfs_for_ksu.patch`.
   - В [`patches/ksun/susfs_v2.4.0/`](patches/ksun/susfs_v2.4.0/) добавлены обновлённые фикс-патчи под актуальную структуру `KSUN dev` (`init.c`, `boot_event.c`, `Kbuild`, `ksu.h`, `pkg_observer.c`, `sepolicy.c`, `sulog/event.c`, `sulog/event.h`), а поиск `.rej` выполняется рекурсивно (`find ./kernel -name "*.rej"`).
3. **Автовыбор SUSFS**:
   - Для каждой сборки автоматически резолвится последний коммит ветки `gki-android15-6.6` из `gitlab.com/simonpunk/susfs4ksu` (с fallback с archive на `git fetch` при GitLab 403), реальная версия читается из `include/linux/susfs.h`.
   - Скрипт [`scripts/patch_kallsyms.py`](scripts/patch_kallsyms.py) условно исправляет `scripts/kallsyms.c` (`HIDE_KSU_SUSFS_SYMBOLS`), объявляя `p` только если переменная ещё не объявлена в функции.
4. **Built-in NoMount (`enable_nomount`, по умолчанию `true`)** — [`maxsteeel/nomount`](https://github.com/maxsteeel/nomount):
   - Встроенная VFS-подсистема перенаправления путей в RAM (`CONFIG_NOMOUNT=y`, `CONFIG_KEYS=y`) без overlayfs/bind-mount и без загрязнения `/proc/mounts` (совместима с SUSFS `v2.4.0`, FinaSU и KSUN).
   - Используется последний стабильный релиз-тег `v*` (или произвольный `nomount_ref` в action). Для управления модулями в userspace установите companion-метамодуль `NoMount` из [релизов `maxsteeel/nomount`](https://github.com/maxsteeel/nomount/releases), соответствующий версии в ядре.

---

## Состав патчей и переключатели workflow

### Игры и производительность (`enable_gaming_opt`, по умолчанию `true`)
- **HMBird / FengChi SCX**: отдельные патчи для OP13, OP13T, OP13s (A15/A16) + `overwriter.patch` + `hmbird_config.patch`.
- **NTSync**: синхронизация Windows NT примитивов для Winlator / Mobox / Box64 (`CONFIG_NTSYNC=y`).
- **CPU / Память / F2FS**: `optimized_mem_operations`, `optimise_memcmp`, `mem_opt_prefetch`, `clear_page_16bytes_align`, `file_struct_8bytes_align`, `int_sqrt`, `use_unlikely_wrap_cpufreq`, `adjust_cpu_scan_order`, `disable_cache_hot_buddy`, `minimise_wakeup_time`, `f2fs_reduce_congestion`, `f2fs_enlarge_min_fsync_blocks`, `reduce_gc_thread_sleep_time`, `reduce_cache_pressure`.
- **Автодетекция**: `CONFIG_MQ_IOSCHED_ADIOS=y` (ADIOS I/O scheduler) и `CONFIG_REKERNEL=y`, если присутствуют в исходниках.
- **ZRAM LZ4-ARMv8 + ZSTD (`enable_zram_lz4_zstd`)**: патчи из [`patches/sm8750/zram/`](patches/sm8750/zram/) с жёстким сохранением `CONFIG_ZRAM=m` и `CONFIG_ZSMALLOC=m` (чтобы не ломать загрузку кастомных рекавери) и встроенным `CONFIG_CRYPTO_LZ4=y`.
- **Компилятор**: ZyC Clang 19, `-mcpu=oryon-1`, `ThinLTO`, `MLGO`, выбор `O2`/`O3`, опционально `CONFIG_KPM=y` (`enable_kpm`).

### Автономность и нагрев (`enable_battery_opt`, по умолчанию `true`)
- Глобальный таймаут 10 с на залипающие wakelock'и (`add_timeout_wakelocks_globally`).
- Снижение холостых пробуждений (`avoid_extra_s2idle_wake_attempts`, `reduce_pci_pme_wakeups`, `reduce_freeze_timeout`, `increase_ext4_default_commit_age`).
- Ограничение завышенных минимальных частот (`add_limitation_scaling_min_freq` + `re_write_limitation_scaling_min_freq`).
- Отключение отладочного спама в ядре (`silence_irq_cpu_logspam`, `silence_system_logspam`) и отключение логирования SUSFS (`# CONFIG_KSU_SUSFS_ENABLE_LOG is not set`, включается только через `enable_susfs_log`).
- **MGLRU** (`CONFIG_LRU_GEN=y`, `CONFIG_LRU_GEN_ENABLED=y`) и ускоренная USB SDP зарядка **900 мА** (`0001-misc-oplus-sdp-900ma.patch`).

### Сеть (`enable_network_opt`, по умолчанию `true`)
- **BBRv3** (`0001-net-tcp-backport-BBRv3-to-android15-6.6.patch`) + выбор алгоритмом по умолчанию (`bbr3_as_default`).
- **Queue Disciplines**: `FQ`, `FQ_CODEL`, `CAKE`, `PIE`, `FQ_PIE` для снижения bufferbloat и скачков пинга.
- **WireGuard** в ядре (`enable_wireguard` -> `CONFIG_WIREGUARD=y`).
- **TTL / HL / IPSet / IPv6 NAT**: корректные символы ядра 6.6 (`CONFIG_NETFILTER_XT_SET=y`, `CONFIG_NETFILTER_XT_TARGET_HL=y`, `CONFIG_NETFILTER_XT_MATCH_HL=y`, `CONFIG_IP6_NF_NAT=y`, `CONFIG_BPF_STREAM_PARSER=y`), `increase_sk_mem_packets.patch`, `fake_config.patch` и `config.patch`.

### Безопасность и стабильность SM8750
- Восстановление отсутствующего vendor-хука `android_vh_mm_get_zone_mark` ([`scripts/restore_vendor_hooks.py`](scripts/restore_vendor_hooks.py)) для корректной загрузки `oplus_bsp_zram_opt` на свежих OTA ColorOS/OOS.
- **Baseband Guard (`BBG`)** с принудительно отключённой блокировкой записи в разделы восстановления и загрузки (`CONFIG_BBG_BLOCK_RECOVERY=n`, `CONFIG_BBG_BLOCK_BOOT=n`).
- `unicode_bypass_fix_6.1+.patch`, `hide_adb_jdwp_sockets.patch`, `cve-2026-43499-rtmutex-6.6.patch` (с `--dry-run` защитой), `apply_kernel_compat.py` (Stage 1 & 2) и обязательный аудит итогового `.config` через [`scripts/audit_defconfig.py`](scripts/audit_defconfig.py).

---

## Первый запуск на GitHub

1. Инициализируйте репозиторий и отправьте его на GitHub:
   ```bash
   cd OP13_Kernel_Builder
   git init -b main
   git add .
   git commit -m "Initial OP13/13T/13s built-in FinaSU/KSUN + Auto-SUSFS builder"
   git remote add origin https://github.com/<ВАШ_ЛОГИН>/OP13_Kernel_Builder.git
   git push -u origin main
   ```
2. В настройках репозитория **Settings → Actions → General → Workflow permissions** включите **Read and write permissions**.
3. При первом запуске workflow **Build and Release OP13/13T/13s Kernels** включите `sync_toolchains: true` (или один раз запустите **ToolChains Generator**), чтобы зазеркалировать тулчейны в релиз `toolchain-cache`.
4. Прошивайте готовый `AK3_*.zip` через Kernel Flasher / Horizon Kernel Flasher или TWRP/OrangeFox (сделайте бэкап `boot.img` / `init_boot.img` заранее) и установите соответствующий APK-менеджер из того же релиза.
