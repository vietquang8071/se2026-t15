"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLayoutEffect, useRef, useState } from "react";
import type { ChangeEvent, DragEvent, FormEvent } from "react";
import { AppApiError, connectionMessage, requestApp } from "@/lib/app-api";
import type { Meeting } from "@/lib/app-api";
import { meetingApi } from "@/lib/meeting-api";
import { meetingFieldErrors, parseMeetingForm } from "@/lib/meeting-validation";
import type { MeetingErrors } from "@/lib/meeting-validation";
import { errorCode, workflowMessage } from "@/lib/meeting-workflow";
import { redirectIfSignedOut } from "./account-workspace";
import Icon from "./icon";
import { Button, TextField } from "./ui";

const MAX_UPLOAD_BYTES = 100_000_000;
const SUPPORTED_FILE_PATTERN = /\.(wav|mp3|m4a|webm|mp4)$/i;

function formatFileSize(size: number) {
  if (size < 1024 * 1024) return `${Math.max(1, Math.round(size / 1024))} KB`;
  return `${(size / (1024 * 1024)).toFixed(1)} MB`;
}

function validateSelectedFile(file: File): string | null {
  if (!file.size) return "File đang trống. Hãy chọn một file audio khác.";
  if (file.size > MAX_UPLOAD_BYTES)
    return "File vượt quá giới hạn 100 MB. Hãy chọn file nhỏ hơn.";
  if (!SUPPORTED_FILE_PATTERN.test(file.name)) {
    return "Định dạng chưa được hỗ trợ. Hãy chọn file WAV, MP3, M4A, WebM hoặc MP4.";
  }
  return null;
}

type SubmitStage = "creating" | "uploading" | "starting" | null;

export default function CreateMeeting({
  onCreated,
}: {
  onCreated: () => void;
}) {
  const router = useRouter();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [date, setDate] = useState("");
  const [participants, setParticipants] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [retentionDays, setRetentionDays] = useState<30 | 60>(30);
  const [pauseBeforeExtraction, setPauseBeforeExtraction] = useState(true);
  const [isDragging, setIsDragging] = useState(false);
  const [fileError, setFileError] = useState("");
  const [errors, setErrors] = useState<MeetingErrors>({});
  const [message, setMessage] = useState("");
  const [stage, setStage] = useState<SubmitStage>(null);
  const [created, setCreated] = useState<Meeting>();
  const [recovery, setRecovery] = useState<{
    meeting: Meeting;
    uploaded: boolean;
  } | null>(null);
  const request = useRef<AbortController | null>(null);

  const pending = stage !== null;
  const metadataLocked = pending || recovery !== null;

  useLayoutEffect(() => {
    function resetPending() {
      request.current?.abort();
      request.current = null;
      setStage(null);
    }

    window.addEventListener("pagehide", resetPending);
    return () => {
      window.removeEventListener("pagehide", resetPending);
      resetPending();
    };
  }, []);

  function pickFile(next: File | undefined) {
    if (!next) return;
    const error = validateSelectedFile(next);
    if (error) {
      setFile(null);
      setFileError(error);
      return;
    }
    setFile(next);
    setFileError("");
    setMessage("");
  }

  function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    pickFile(event.target.files?.[0]);
    event.target.value = "";
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setIsDragging(false);
    if (pending) return;
    pickFile(event.dataTransfer.files?.[0]);
  }

  function clearFile() {
    setFile(null);
    setFileError("");
    if (fileInputRef.current) fileInputRef.current.value = "";
  }

  function resetForNewMeeting() {
    setRecovery(null);
    setCreated(undefined);
    setMessage("");
    setErrors({});
    setTitle("");
    setDate("");
    setParticipants("");
    clearFile();
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (request.current) return;

    let meeting: Meeting | undefined = recovery?.meeting;
    let uploaded = recovery?.uploaded ?? false;

    if (!meeting) {
      const parsed = parseMeetingForm(title, date, participants);
      setErrors(parsed.errors);
      setMessage("");
      setCreated(undefined);
      if (Object.keys(parsed.errors).length || fileError) return;

      const controller = new AbortController();
      request.current = controller;
      setStage("creating");

      try {
        meeting = await requestApp<Meeting>("/api/meetings", {
          method: "POST",
          body: parsed.input,
          signal: controller.signal,
        });
        if (controller.signal.aborted) return;

        if (!file) {
          setTitle("");
          setDate("");
          setParticipants("");
          setCreated(meeting);
          onCreated();
          return;
        }

        const api = meetingApi(meeting.id);
        setStage("uploading");
        await api.upload(file, retentionDays, controller.signal);
        if (controller.signal.aborted) return;
        uploaded = true;

        setStage("starting");
        await api.dispatch(false, controller.signal, {
          pauseBeforeExtraction,
        });
        if (controller.signal.aborted) return;

        setTitle("");
        setDate("");
        setParticipants("");
        setFile(null);
        setRecovery(null);
        setCreated(meeting);
        onCreated();
        router.push(`/meetings/${encodeURIComponent(meeting.id)}`);
      } catch (error) {
        if (controller.signal.aborted || redirectIfSignedOut(error)) return;
        if (meeting) {
          // Meeting already exists: resume upload/dispatch instead of creating a duplicate.
          setRecovery({ meeting, uploaded });
          setCreated(meeting);
          onCreated();
          setMessage(
            workflowMessage(
              errorCode(error),
              connectionMessage(
                error,
                uploaded
                  ? "Bản ghi đã được tải lên nhưng chưa thể khởi chạy xử lý. Thử khởi chạy lại hoặc mở chi tiết cuộc họp."
                  : "Cuộc họp đã được tạo nhưng chưa thể tải tệp lên. Thử tải lại tệp hoặc mở chi tiết cuộc họp.",
              ),
            ),
          );
        } else if (
          error instanceof AppApiError &&
          error.code === "VALIDATION_ERROR"
        ) {
          setErrors(meetingFieldErrors(error.fields));
          setMessage("Kiểm tra thông tin cuộc họp.");
        } else {
          setMessage(
            `${connectionMessage(error, "Không thể xác nhận cuộc họp đã được tạo.")} Kiểm tra lịch sử trước khi gửi lại.`,
          );
          // A failed response can arrive after the database write succeeded.
          onCreated();
        }
      } finally {
        if (!controller.signal.aborted) {
          setStage(null);
          request.current = null;
        }
      }
      return;
    }

    if (!uploaded && (!file || fileError)) {
      setMessage("Chọn tệp audio/video hợp lệ để tiếp tục tải lên.");
      return;
    }

    const controller = new AbortController();
    request.current = controller;
    setMessage("");
    try {
      const api = meetingApi(meeting.id);
      if (!uploaded && file) {
        setStage("uploading");
        await api.upload(file, retentionDays, controller.signal);
        if (controller.signal.aborted) return;
        uploaded = true;
      }

      setStage("starting");
      await api.dispatch(false, controller.signal, {
        pauseBeforeExtraction,
      });
      if (controller.signal.aborted) return;

      setTitle("");
      setDate("");
      setParticipants("");
      setFile(null);
      setRecovery(null);
      setCreated(meeting);
      onCreated();
      router.push(`/meetings/${encodeURIComponent(meeting.id)}`);
    } catch (error) {
      if (controller.signal.aborted || redirectIfSignedOut(error)) return;
      setRecovery({ meeting, uploaded });
      setMessage(
        workflowMessage(
          errorCode(error),
          connectionMessage(
            error,
            uploaded
              ? "Bản ghi đã được tải lên nhưng chưa thể khởi chạy xử lý. Thử lại hoặc mở chi tiết cuộc họp."
              : "Chưa thể tải tệp lên cho cuộc họp đã tạo. Thử lại hoặc mở chi tiết cuộc họp.",
          ),
        ),
      );
    } finally {
      if (!controller.signal.aborted) {
        setStage(null);
        request.current = null;
      }
    }
  }

  const submitLabel =
    stage === "uploading"
      ? "Đang tải file…"
      : stage === "starting"
        ? "Đang khởi chạy xử lý…"
        : stage === "creating"
          ? "Đang tạo…"
          : recovery
            ? recovery.uploaded
              ? "Thử khởi chạy xử lý"
              : "Thử tải lên & xử lý"
            : file
              ? "Tạo & xử lý ngay"
              : "Tạo cuộc họp";

  return (
    <section
      className="pilot-card form-card studio-create-card"
      aria-labelledby="create-meeting-heading"
    >
      <div className="card-heading">
        <span className="card-heading-icon">
          <Icon name="document" size={17} />
        </span>
        <div>
          <h2 id="create-meeting-heading" className="card-title">
            Thông tin cuộc họp
          </h2>
          <p className="card-subtitle">
            Nhập thông tin cơ bản và kéo thả file audio/video để xử lý ngay.
          </p>
        </div>
      </div>

      <form
        className="pilot-form"
        onSubmit={submit}
        noValidate
        aria-busy={pending}
      >
        <div className="field-grid">
          <TextField
            id="meeting-title"
            label="Tiêu đề"
            fullWidth
            placeholder="Ví dụ: Họp kế hoạch sản phẩm tháng 10"
            value={title}
            required
            disabled={metadataLocked}
            error={errors.title}
            onChange={(event) => {
              setTitle(event.target.value);
              setErrors((current) => ({ ...current, title: undefined }));
            }}
          />

          <TextField
            id="meeting-date"
            label="Ngày họp"
            type="date"
            value={date}
            min="0001-01-01"
            max="9999-12-31"
            required
            disabled={metadataLocked}
            error={errors.anchor_date}
            onChange={(event) => {
              setDate(event.target.value);
              setErrors((current) => ({ ...current, anchor_date: undefined }));
            }}
          />

          <div className="field">
            <label htmlFor="meeting-participants" className="field-label">
              Người tham gia
            </label>
            <textarea
              id="meeting-participants"
              className="text-input studio-participants-input"
              rows={2}
              placeholder={"Nguyễn Minh Anh\nTrần Quốc Bảo"}
              value={participants}
              disabled={metadataLocked}
              aria-invalid={Boolean(errors.participants)}
              aria-describedby={
                errors.participants
                  ? "participants-hint participants-error"
                  : "participants-hint"
              }
              onChange={(event) => {
                setParticipants(event.target.value);
                setErrors((current) => ({
                  ...current,
                  participants: undefined,
                }));
              }}
            />
            <p className="field-hint" id="participants-hint">
              Mỗi người một dòng. Có thể để trống hoặc bổ sung sau.
            </p>
            {errors.participants && (
              <p className="field-error" id="participants-error" role="alert">
                {errors.participants}
              </p>
            )}
          </div>

          <div className="field field-full">
            <span className="field-label" id="quick-audio-file-label">
              File audio / video{" "}
              <span className="studio-optional-tag">(tùy chọn)</span>
            </span>
            <input
              ref={fileInputRef}
              className="visually-hidden-input"
              type="file"
              accept=".mp3,.m4a,.wav,.webm,.mp4,audio/mpeg,audio/mp4,audio/wav,audio/webm,video/webm,video/mp4"
              aria-labelledby="quick-audio-file-label"
              aria-describedby={fileError ? "quick-file-error" : undefined}
              aria-invalid={Boolean(fileError)}
              disabled={pending}
              onChange={handleFileChange}
            />
            <div
              className="dropzone"
              data-dragging={isDragging}
              onDragEnter={(event) => {
                event.preventDefault();
                if (!pending) setIsDragging(true);
              }}
              onDragOver={(event) => event.preventDefault()}
              onDragLeave={(event) => {
                if (event.currentTarget === event.target) setIsDragging(false);
              }}
              onDrop={handleDrop}
            >
              {file ? (
                <div className="studio-selected-file-wrap">
                  <div className="selected-file">
                    <span className="file-icon">
                      <Icon name="file" size={18} />
                    </span>
                    <div className="selected-file-details">
                      <p className="selected-file-name">{file.name}</p>
                      <p className="selected-file-size">
                        {formatFileSize(file.size)}
                      </p>
                    </div>
                    <button
                      className="icon-button"
                      type="button"
                      aria-label="Xóa file đã chọn"
                      disabled={pending}
                      onClick={clearFile}
                    >
                      <Icon name="close" size={16} />
                    </button>
                  </div>
                  <label className="studio-inline-retention">
                    Thời gian lưu bản ghi
                    <select
                      className="studio-select"
                      value={retentionDays}
                      disabled={pending}
                      onChange={(event) =>
                        setRetentionDays(event.target.value === "60" ? 60 : 30)
                      }
                    >
                      <option value={30}>30 ngày</option>
                      <option value={60}>60 ngày</option>
                    </select>
                  </label>
                  <label className="studio-review-checkbox">
                    <input
                      type="checkbox"
                      checked={pauseBeforeExtraction}
                      disabled={pending}
                      onChange={(event) =>
                        setPauseBeforeExtraction(event.target.checked)
                      }
                    />
                    <span>
                      Dừng sau khi phiên âm để sửa tên người nói &amp; lời thoại
                      trước khi gọi AI tạo biên bản
                    </span>
                  </label>
                </div>
              ) : (
                <button
                  className="dropzone-button"
                  type="button"
                  disabled={pending}
                  onClick={() => fileInputRef.current?.click()}
                >
                  <span className="upload-icon">
                    <Icon name="upload" size={18} />
                  </span>
                  <span className="dropzone-title">
                    <span className="dropzone-link">Chọn file</span> hoặc kéo
                    thả vào đây
                  </span>
                  <span className="dropzone-detail">
                    MP3, M4A, WAV, WebM hoặc MP4 · tối đa 100 MB · 60 phút
                  </span>
                </button>
              )}
            </div>
            {fileError && (
              <p id="quick-file-error" className="field-error" role="alert">
                {fileError}
              </p>
            )}
          </div>
        </div>

        <div className="form-footer">
          <p className="local-note">
            <Icon name="info" size={14} />
            {recovery
              ? "Cuộc họp đã được tạo sẵn. Bấm thử lại để tiếp tục đúng cuộc họp này mà không tạo trùng."
              : file
                ? pauseBeforeExtraction
                  ? "Hệ thống sẽ tạo cuộc họp, phiên âm xong và dừng lại để bạn rà soát tên người nói trước khi tạo biên bản AI."
                  : "Hệ thống sẽ tạo cuộc họp, tải bản ghi lên và chạy trọn gói phiên âm + tạo biên bản AI."
                : "Chọn file ngay tại đây để tải lên và xử lý, hoặc tạo cuộc họp trước rồi tải file sau."}
          </p>
          <div className="meeting-search-actions">
            {recovery && (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={pending}
                onClick={resetForNewMeeting}
              >
                Tạo cuộc họp khác
              </Button>
            )}
            <Button type="submit" disabled={pending}>
              {submitLabel} <Icon name="chevron-right" size={15} />
            </Button>
          </div>
        </div>
      </form>

      {message && (
        <p className="field-error pilot-feedback" role="alert">
          {message}
        </p>
      )}
      {created && (
        <div className="studio-feedback-banner pilot-feedback" role="status">
          <span>Đã tạo cuộc họp.</span>
          <Link href={`/meetings/${encodeURIComponent(created.id)}`}>
            Mở chi tiết
          </Link>
        </div>
      )}
    </section>
  );
}
