"use client";

import Link from "next/link";
import { useLayoutEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { AppApiError, connectionMessage, requestApp } from "@/lib/app-api";
import type { Meeting } from "@/lib/app-api";
import { meetingFieldErrors, parseMeetingForm } from "@/lib/meeting-validation";
import type { MeetingErrors } from "@/lib/meeting-validation";
import { redirectIfSignedOut } from "./account-workspace";
import Icon from "./icon";
import { Button, TextField } from "./ui";

export default function CreateMeeting({
  onCreated,
}: {
  onCreated: () => void;
}) {
  const [title, setTitle] = useState("");
  const [date, setDate] = useState("");
  const [participants, setParticipants] = useState("");
  const [errors, setErrors] = useState<MeetingErrors>({});
  const [message, setMessage] = useState("");
  const [pending, setPending] = useState(false);
  const [created, setCreated] = useState<Meeting>();
  const request = useRef<AbortController | null>(null);

  useLayoutEffect(() => {
    function resetPending() {
      request.current?.abort();
      request.current = null;
      setPending(false);
    }

    window.addEventListener("pagehide", resetPending);
    return () => {
      window.removeEventListener("pagehide", resetPending);
      resetPending();
    };
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (request.current) return;
    const parsed = parseMeetingForm(title, date, participants);
    setErrors(parsed.errors);
    setMessage("");
    setCreated(undefined);
    if (Object.keys(parsed.errors).length) return;

    const controller = new AbortController();
    request.current = controller;
    setPending(true);
    try {
      const meeting = await requestApp<Meeting>("/api/meetings", {
        method: "POST",
        body: parsed.input,
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      setTitle("");
      setDate("");
      setParticipants("");
      setCreated(meeting);
      onCreated();
    } catch (error) {
      if (controller.signal.aborted || redirectIfSignedOut(error)) return;
      if (error instanceof AppApiError && error.code === "VALIDATION_ERROR") {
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
        setPending(false);
        request.current = null;
      }
    }
  }

  return (
    <section className="pilot-card" aria-labelledby="create-meeting-heading">
      <div className="studio-card-header">
        <h2 id="create-meeting-heading">
          <Icon name="plus" size={16} /> Tạo cuộc họp
        </h2>
      </div>
      <form
        className="pilot-form"
        onSubmit={submit}
        noValidate
        aria-busy={pending}
      >
        <TextField
          id="meeting-title"
          label="Tiêu đề"
          placeholder="Ví dụ: Họp rà soát tiến độ quý IV"
          value={title}
          required
          disabled={pending}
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
          disabled={pending}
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
            className="text-input pilot-textarea"
            rows={4}
            placeholder={"Nguyễn Minh Anh\nTrần Quốc Bảo"}
            value={participants}
            disabled={pending}
            aria-invalid={Boolean(errors.participants)}
            aria-describedby={
              errors.participants
                ? "participants-hint participants-error"
                : "participants-hint"
            }
            onChange={(event) => {
              setParticipants(event.target.value);
              setErrors((current) => ({ ...current, participants: undefined }));
            }}
          />
          <p className="field-hint" id="participants-hint">
            Mỗi người một dòng. Có thể để trống.
          </p>
          {errors.participants && (
            <p className="field-error" id="participants-error" role="alert">
              {errors.participants}
            </p>
          )}
        </div>
        <Button type="submit" disabled={pending}>
          <Icon name="plus" size={15} />
          {pending ? "Đang tạo…" : "Tạo cuộc họp"}
        </Button>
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
