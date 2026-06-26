from __future__ import annotations

import math
import queue
import threading
import traceback
from dataclasses import dataclass
from pathlib import Path
from tkinter import (
    BOTH,
    END,
    LEFT,
    RIGHT,
    VERTICAL,
    BooleanVar,
    StringVar,
    Tk,
    filedialog,
    messagebox,
)
from tkinter import scrolledtext, ttk
from typing import Callable

from PIL import Image, ImageOps, UnidentifiedImageError


APP_NAME = "图片批量处理工具"
SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
OUTPUT_FORMATS = {
    "WEBP": (".webp", "WEBP"),
    "PNG": (".png", "PNG"),
    "JPG": (".jpg", "JPEG"),
}


@dataclass(frozen=True)
class ProcessingOptions:
    width: int = 800
    height: int = 800
    output_format: str = "WEBP"
    quality: int = 90


@dataclass(frozen=True)
class ProcessedItem:
    input_path: Path
    output_path: Path | None
    error: str | None = None

    @property
    def success(self) -> bool:
        return self.error is None


def normalize_output_format(output_format: str) -> str:
    value = output_format.strip().upper()
    if value == "JPEG":
        value = "JPG"
    if value not in OUTPUT_FORMATS:
        raise ValueError("输出格式必须是 WEBP、PNG 或 JPG。")
    return value


def validate_options(options: ProcessingOptions) -> ProcessingOptions:
    width = int(options.width)
    height = int(options.height)
    quality = int(options.quality)
    output_format = normalize_output_format(options.output_format)

    if width <= 0 or height <= 0:
        raise ValueError("宽度和高度必须大于 0。")
    if width > 20000 or height > 20000:
        raise ValueError("宽度和高度不能超过 20000。")
    if quality < 1 or quality > 100:
        raise ValueError("质量必须在 1 到 100 之间。")

    return ProcessingOptions(
        width=width,
        height=height,
        output_format=output_format,
        quality=quality,
    )


def center_crop_cover(image: Image.Image, width: int, height: int) -> Image.Image:
    if image.width <= 0 or image.height <= 0:
        raise ValueError("图片尺寸无效。")

    scale = max(width / image.width, height / image.height)
    resized_width = max(width, int(math.ceil(image.width * scale)))
    resized_height = max(height, int(math.ceil(image.height * scale)))
    resized = image.convert("RGBA").resize((resized_width, resized_height), Image.Resampling.LANCZOS)

    left = max(0, (resized_width - width) // 2)
    top = max(0, (resized_height - height) // 2)
    return resized.crop((left, top, left + width, top + height))


def save_processed_image(image: Image.Image, output_path: Path, options: ProcessingOptions) -> None:
    output_format = normalize_output_format(options.output_format)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if output_format == "JPG":
        background = Image.new("RGB", image.size, (255, 255, 255))
        if image.mode == "RGBA":
            background.paste(image, mask=image.getchannel("A"))
        else:
            background.paste(image.convert("RGB"))
        background.save(output_path, "JPEG", quality=options.quality, optimize=True)
        return

    if output_format == "PNG":
        image.save(output_path, "PNG", optimize=True)
        return

    image.save(output_path, "WEBP", quality=options.quality, method=6)


def process_image(input_path: Path | str, output_path: Path | str, options: ProcessingOptions) -> None:
    validated = validate_options(options)
    source_path = Path(input_path)
    destination_path = Path(output_path)

    with Image.open(source_path) as source:
        source = ImageOps.exif_transpose(source)
        processed = center_crop_cover(source, validated.width, validated.height)
        save_processed_image(processed, destination_path, validated)


def find_supported_images(folder: Path, include_subfolders: bool) -> list[Path]:
    candidates = folder.rglob("*") if include_subfolders else folder.iterdir()
    return sorted(
        path
        for path in candidates
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS
    )


def reserve_output_path(path: Path, used_outputs: set[str]) -> Path:
    candidate = path
    index = 2

    while True:
        key = str(candidate.resolve()).casefold()
        if key not in used_outputs and not candidate.exists():
            used_outputs.add(key)
            return candidate
        candidate = path.with_name(f"{path.stem}_{index}{path.suffix}")
        index += 1


def build_output_path(input_path: Path, output_dir: Path, options: ProcessingOptions, used_outputs: set[str]) -> Path:
    output_format = normalize_output_format(options.output_format)
    extension = OUTPUT_FORMATS[output_format][0]
    return reserve_output_path(output_dir / f"{input_path.stem}{extension}", used_outputs)


def process_batch(
    input_paths: list[Path],
    output_dir: Path,
    options: ProcessingOptions,
    on_item: Callable[[ProcessedItem], None] | None = None,
) -> list[ProcessedItem]:
    validated = validate_options(options)
    output_dir.mkdir(parents=True, exist_ok=True)
    used_outputs: set[str] = set()
    results: list[ProcessedItem] = []

    for input_path in input_paths:
        output_path: Path | None = None
        try:
            output_path = build_output_path(input_path, output_dir, validated, used_outputs)
            process_image(input_path, output_path, validated)
            item = ProcessedItem(input_path=input_path, output_path=output_path)
        except (OSError, ValueError, UnidentifiedImageError) as exc:
            item = ProcessedItem(input_path=input_path, output_path=output_path, error=str(exc))
        except Exception as exc:
            item = ProcessedItem(input_path=input_path, output_path=output_path, error=format_unexpected_error(exc))

        results.append(item)
        if on_item is not None:
            on_item(item)

    return results


def format_unexpected_error(exc: BaseException) -> str:
    return "".join(traceback.format_exception_only(type(exc), exc)).strip()


class BatchImageProcessorApp:
    def __init__(self, root: Tk) -> None:
        self.root = root
        self.root.title(APP_NAME)
        self.root.geometry("860x620")
        self.root.minsize(780, 560)

        self.files: list[Path] = []
        self.include_subfolders = BooleanVar(value=False)
        self.output_dir = StringVar(value="")
        self.width = StringVar(value="800")
        self.height = StringVar(value="800")
        self.output_format = StringVar(value="WEBP")
        self.quality = StringVar(value="90")
        self.count_text = StringVar(value="已选择 0 张")
        self.status_text = StringVar(value="请选择图片或文件夹")
        self.progress_text = StringVar(value="0 / 0")

        self.result_queue: queue.Queue[tuple[str, object]] = queue.Queue()
        self.worker_thread: threading.Thread | None = None
        self.total_count = 0
        self.done_count = 0
        self.success_count = 0
        self.failed_count = 0

        self._build_ui()

    def _build_ui(self) -> None:
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)

        main = ttk.Frame(self.root, padding=16)
        main.grid(row=0, column=0, sticky="nsew")
        main.columnconfigure(0, weight=1)
        main.rowconfigure(5, weight=1)

        ttk.Label(main, text=APP_NAME, font=("Microsoft YaHei UI", 17, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(main, text="批量统一图片尺寸，居中裁切铺满，并导出为 WebP / PNG / JPG。").grid(
            row=1, column=0, sticky="w", pady=(4, 14)
        )

        input_frame = ttk.LabelFrame(main, text="图片来源", padding=12)
        input_frame.grid(row=2, column=0, sticky="ew")
        input_frame.columnconfigure(3, weight=1)

        ttk.Button(input_frame, text="选择图片", command=self.choose_files).grid(row=0, column=0, sticky="w")
        ttk.Button(input_frame, text="选择文件夹", command=self.choose_folder).grid(row=0, column=1, sticky="w", padx=(8, 0))
        ttk.Checkbutton(input_frame, text="包含子文件夹", variable=self.include_subfolders).grid(
            row=0, column=2, sticky="w", padx=(14, 0)
        )
        ttk.Label(input_frame, textvariable=self.count_text).grid(row=0, column=3, sticky="e")

        output_frame = ttk.LabelFrame(main, text="导出设置", padding=12)
        output_frame.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        output_frame.columnconfigure(1, weight=1)

        ttk.Button(output_frame, text="选择输出位置", command=self.choose_output_dir).grid(row=0, column=0, sticky="w")
        ttk.Entry(output_frame, textvariable=self.output_dir).grid(row=0, column=1, sticky="ew", padx=(8, 0))

        size_frame = ttk.Frame(output_frame)
        size_frame.grid(row=1, column=0, columnspan=2, sticky="w", pady=(12, 0))

        ttk.Label(size_frame, text="宽度").pack(side=LEFT)
        ttk.Entry(size_frame, textvariable=self.width, width=8).pack(side=LEFT, padx=(6, 12))
        ttk.Label(size_frame, text="高度").pack(side=LEFT)
        ttk.Entry(size_frame, textvariable=self.height, width=8).pack(side=LEFT, padx=(6, 18))
        ttk.Label(size_frame, text="格式").pack(side=LEFT)
        ttk.Combobox(
            size_frame,
            textvariable=self.output_format,
            values=("WEBP", "PNG", "JPG"),
            width=8,
            state="readonly",
        ).pack(side=LEFT, padx=(6, 18))
        ttk.Label(size_frame, text="质量").pack(side=LEFT)
        ttk.Entry(size_frame, textvariable=self.quality, width=6).pack(side=LEFT, padx=(6, 0))

        action_frame = ttk.Frame(main)
        action_frame.grid(row=4, column=0, sticky="ew", pady=(12, 0))
        action_frame.columnconfigure(1, weight=1)

        self.start_button = ttk.Button(action_frame, text="开始处理", command=self.start_processing)
        self.start_button.grid(row=0, column=0, sticky="w")
        self.progress = ttk.Progressbar(action_frame, mode="determinate")
        self.progress.grid(row=0, column=1, sticky="ew", padx=(12, 12))
        ttk.Label(action_frame, textvariable=self.progress_text, width=12).grid(row=0, column=2, sticky="e")

        log_frame = ttk.LabelFrame(main, text="处理日志", padding=10)
        log_frame.grid(row=5, column=0, sticky="nsew", pady=(12, 0))
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)

        self.log_box = scrolledtext.ScrolledText(log_frame, height=12, wrap="word")
        self.log_box.grid(row=0, column=0, sticky="nsew")
        self.log_box.configure(state="disabled")

        footer = ttk.Frame(main)
        footer.grid(row=6, column=0, sticky="ew", pady=(10, 0))
        ttk.Label(footer, textvariable=self.status_text).pack(side=LEFT)
        ttk.Button(footer, text="清空列表", command=self.clear_files).pack(side=RIGHT)

    def choose_files(self) -> None:
        filenames = filedialog.askopenfilenames(
            title="选择图片",
            filetypes=[("图片文件", "*.jpg *.jpeg *.png *.webp"), ("所有文件", "*.*")],
        )
        if not filenames:
            return

        self.files = [Path(filename) for filename in filenames]
        self._refresh_file_count("已选择图片")
        self.log(f"选择图片：{len(self.files)} 张")

    def choose_folder(self) -> None:
        directory = filedialog.askdirectory(title="选择图片文件夹")
        if not directory:
            return

        folder = Path(directory)
        files = find_supported_images(folder, self.include_subfolders.get())
        if not files:
            messagebox.showinfo(APP_NAME, "这个文件夹里没有找到支持的图片。")
            return

        self.files = files
        self._refresh_file_count("已从文件夹导入图片")
        self.log(f"文件夹导入：{folder}，共 {len(files)} 张")

    def choose_output_dir(self) -> None:
        directory = filedialog.askdirectory(title="选择输出位置")
        if directory:
            self.output_dir.set(directory)
            self.status_text.set("输出位置已选择，可以开始处理")

    def clear_files(self) -> None:
        if self.worker_thread and self.worker_thread.is_alive():
            return
        self.files = []
        self.total_count = 0
        self.done_count = 0
        self.success_count = 0
        self.failed_count = 0
        self.progress.configure(maximum=0, value=0)
        self.count_text.set("已选择 0 张")
        self.progress_text.set("0 / 0")
        self.status_text.set("请选择图片或文件夹")
        self.log("已清空图片列表")

    def _refresh_file_count(self, status: str) -> None:
        self.count_text.set(f"已选择 {len(self.files)} 张")
        self.progress.configure(maximum=len(self.files), value=0)
        self.progress_text.set(f"0 / {len(self.files)}")
        self.status_text.set(f"{status}，请选择输出位置后开始处理")

    def start_processing(self) -> None:
        if self.worker_thread and self.worker_thread.is_alive():
            return
        if not self.files:
            messagebox.showwarning(APP_NAME, "请先选择要处理的图片。")
            return

        try:
            options = ProcessingOptions(
                width=int(self.width.get().strip()),
                height=int(self.height.get().strip()),
                output_format=self.output_format.get(),
                quality=int(self.quality.get().strip()),
            )
            options = validate_options(options)
        except ValueError as exc:
            messagebox.showwarning(APP_NAME, str(exc))
            return

        output_dir_value = self.output_dir.get().strip()
        if not output_dir_value:
            messagebox.showwarning(APP_NAME, "请选择输出位置。")
            return

        output_dir = Path(output_dir_value)
        self.total_count = len(self.files)
        self.done_count = 0
        self.success_count = 0
        self.failed_count = 0
        self.progress.configure(maximum=self.total_count, value=0)
        self.progress_text.set(f"0 / {self.total_count}")
        self.status_text.set("正在处理...")
        self.start_button.configure(state="disabled")
        self.log(f"开始处理：{self.total_count} 张，尺寸 {options.width}x{options.height}，格式 {options.output_format}")

        self.worker_thread = threading.Thread(
            target=self._run_batch,
            args=(list(self.files), output_dir, options),
            daemon=True,
        )
        self.worker_thread.start()
        self.root.after(100, self._poll_results)

    def _run_batch(self, files: list[Path], output_dir: Path, options: ProcessingOptions) -> None:
        def on_item(item: ProcessedItem) -> None:
            self.result_queue.put(("item", item))

        process_batch(files, output_dir, options, on_item=on_item)
        self.result_queue.put(("done", None))

    def _poll_results(self) -> None:
        while True:
            try:
                event, payload = self.result_queue.get_nowait()
            except queue.Empty:
                break

            if event == "item":
                self._handle_item(payload)
            elif event == "done":
                self._handle_done()

        if self.worker_thread and self.worker_thread.is_alive():
            self.root.after(100, self._poll_results)

    def _handle_item(self, payload: object) -> None:
        item = payload
        if not isinstance(item, ProcessedItem):
            return

        self.done_count += 1
        if item.success:
            self.success_count += 1
            self.log(f"成功：{item.input_path.name} -> {item.output_path.name if item.output_path else ''}")
        else:
            self.failed_count += 1
            self.log(f"失败：{item.input_path.name}，{item.error}")

        self.progress.configure(value=self.done_count)
        self.progress_text.set(f"{self.done_count} / {self.total_count}")
        self.status_text.set(f"处理中：成功 {self.success_count}，失败 {self.failed_count}")

    def _handle_done(self) -> None:
        self.start_button.configure(state="normal")
        self.status_text.set(f"处理完成：成功 {self.success_count}，失败 {self.failed_count}")
        self.log(f"处理完成：成功 {self.success_count}，失败 {self.failed_count}")

    def log(self, message: str) -> None:
        self.log_box.configure(state="normal")
        self.log_box.insert(END, f"{message}\n")
        self.log_box.see(END)
        self.log_box.configure(state="disabled")


def main() -> None:
    root = Tk()
    app = BatchImageProcessorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
