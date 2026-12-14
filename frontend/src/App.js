
import React, { useState, useRef, useEffect, useCallback } from "react";
import axios from "axios";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import rehypeHighlight from "rehype-highlight";

import {
  Bot, Send, Plus, MessageSquare, Sparkles, User,
  LoaderCircle, ShieldCheck, Menu, FileText, X,
  Paperclip, Copy, Check, Pencil, Trash2, RefreshCw,
  Square, Sun, Moon
} from "lucide-react";

import "highlight.js/styles/github-dark.css";
import "./App.css";

const API_URL = (process.env.REACT_APP_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");
const EMPTY_MESSAGES = [];
const MAX_FILE_SIZE = 25 * 1024 * 1024;


function extractCodeText(node) {

  if (typeof node === "string" || typeof node === "number") {
    return String(node);
  }

  if (Array.isArray(node)) {
    return node.map(extractCodeText).join("");
  }

  if (React.isValidElement(node)) {
    return extractCodeText(node.props.children);
  }

  return "";
}


function MarkdownCodeBlock({ children }) {

  const [copied, setCopied] = useState(false);

  const codeElement = React.Children.toArray(children).find(
    child => React.isValidElement(child) && child.type === "code"
  );

  const codeText = extractCodeText(
    codeElement?.props.children || children
  ).replace(/\n$/, "");

  const className = codeElement?.props.className || "";
  const languageMatch = className.match(/language-(\w+)/);
  const language = languageMatch ? languageMatch[1] : "code";

  const copyCode = async () => {

    try {

      await navigator.clipboard.writeText(codeText);

      setCopied(true);

      setTimeout(() => setCopied(false), 1800);

    } catch {

      setCopied(false);

    }
  };

  return (
    <div className="markdown-code-block">

      <div className="code-block-header">

        <span>{language}</span>

        <button type="button" onClick={copyCode}>
          {copied ? <Check size={14} /> : <Copy size={14} />}
          {copied ? "Copied" : "Copy"}
        </button>

      </div>

      <pre>
        <code className={className}>
          {codeElement?.props.children || codeText}
        </code>
      </pre>

    </div>
  );
}


function AssistantMarkdown({ content }) {

  return (
    <div className="markdown-content">

      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        rehypePlugins={[rehypeHighlight]}
        components={{ pre: MarkdownCodeBlock }}
      >
        {content || ""}
      </ReactMarkdown>

    </div>
  );
}


function App() {

  // Theme preference: use saved preference or follow system theme.
  const [theme, setTheme] = useState(() => {
    const savedTheme = window.localStorage.getItem("lura-theme");

    if (savedTheme === "dark" || savedTheme === "light") {
      return savedTheme;
    }

    return window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
  }, [theme]);

  const toggleTheme = () => {
    setTheme(currentTheme => {
      const nextTheme = currentTheme === "dark" ? "light" : "dark";
      window.localStorage.setItem("lura-theme", nextTheme);
      return nextTheme;
    });
  };


  const [threadId, setThreadId] = useState(
    () => `thread-${Date.now()}`
  );

  const [messagesByThread, setMessagesByThread] = useState({});

  const [question, setQuestion] = useState("");

  const [generatingThreads, setGeneratingThreads] = useState(new Set());

  const [errorsByThread, setErrorsByThread] = useState({});

  const [uploading, setUploading] = useState(false);
  const [uploadStatus, setUploadStatus] = useState("");
  const [attachedFile, setAttachedFile] = useState(null);

  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [attachmentMenuOpen, setAttachmentMenuOpen] = useState(false);

  const [recentChats, setRecentChats] = useState([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");

  // Document management
  const [documents, setDocuments] = useState([]);
  const [documentsLoading, setDocumentsLoading] = useState(false);
  const [documentsError, setDocumentsError] = useState("");
  const [deletingDocumentId, setDeletingDocumentId] = useState(null);

  const [renamingChatId, setRenamingChatId] = useState(null);
  const [renameValue, setRenameValue] = useState("");

  const chatAreaRef = useRef(null);
  const messagesEndRef = useRef(null);
  const fileInputRef = useRef(null);

  const generatingThreadsRef = useRef(new Set());

  // Stores the active fetch controller for each conversation.
  const activeRequestsRef = useRef({});

  // Tracks whether the user is currently near the bottom of the chat.
  const isNearBottomRef = useRef(true);

  const messages = messagesByThread[threadId] || EMPTY_MESSAGES;

  const loading = generatingThreads.has(threadId);

  const error = errorsByThread[threadId] || "";


  // -------------------------------------
  // GENERATION STATE
  // -------------------------------------

  const setThreadGenerating = (selectedThreadId, isGenerating) => {

    const next = new Set(generatingThreadsRef.current);

    if (isGenerating) {
      next.add(selectedThreadId);
    } else {
      next.delete(selectedThreadId);
    }

    generatingThreadsRef.current = next;

    setGeneratingThreads(next);
  };


  // -------------------------------------
  // ERROR STATE
  // -------------------------------------

  const setThreadError = (selectedThreadId, message) => {

    setErrorsByThread(previous => ({
      ...previous,
      [selectedThreadId]: message
    }));
  };


  // -------------------------------------
  // DOCUMENT MANAGEMENT
  // -------------------------------------

  const fetchDocuments = async () => {

    setDocumentsLoading(true);
    setDocumentsError("");

    try {

      const response = await axios.get(
        `${API_URL}/documents`
      );

      setDocuments(response.data.documents || []);

    } catch (err) {

      setDocumentsError(
        err.response?.data?.detail ||
        "Failed to load documents."
      );

    } finally {

      setDocumentsLoading(false);

    }
  };


  const handleDeleteDocument = async (document) => {

    const confirmed = window.confirm(
      `Are you sure you want to delete "${document.filename}"? This will permanently remove the document and its indexed content.`
    );

    if (!confirmed) return;

    setDeletingDocumentId(document.document_id);
    setDocumentsError("");

    try {

      await axios.delete(
        `${API_URL}/documents/${document.document_id}`
      );

      setDocuments(previous =>
        previous.filter(
          item => item.document_id !== document.document_id
        )
      );

      setUploadStatus(
        `${document.filename} deleted successfully.`
      );

    } catch (err) {

      setDocumentsError(
        err.response?.data?.detail ||
        "Failed to delete document."
      );

    } finally {

      setDeletingDocumentId(null);

    }
  };

  // -------------------------------------
  // UPDATE STREAM MESSAGE
  // -------------------------------------

  const updateStreamMessage = (
    selectedThreadId,
    streamId,
    updates
  ) => {

    setMessagesByThread(previous => {

      const threadMessages = [
        ...(previous[selectedThreadId] || [])
      ];

      const messageIndex = threadMessages.findIndex(
        message => message.streamId === streamId
      );

      if (messageIndex === -1) {
        return previous;
      }

      threadMessages[messageIndex] = {
        ...threadMessages[messageIndex],
        ...updates
      };

      return {
        ...previous,
        [selectedThreadId]: threadMessages
      };

    });

  };


  // -------------------------------------
  // REFRESH RECENT CHATS
  // -------------------------------------

  const refreshChats = useCallback(async () => {

    setHistoryLoading(true);
    setHistoryError("");

    try {

      const response = await axios.get(`${API_URL}/chats`);

      setRecentChats(response.data.chats || []);

    } catch (err) {

      setHistoryError(
        err.response?.data?.detail ||
        "Unable to load recent chats."
      );

    } finally {

      setHistoryLoading(false);

    }

  }, []);


  useEffect(() => {

    refreshChats();

  }, [refreshChats]);


  // -------------------------------------
  // SMART AUTOMATIC SCROLL
  // -------------------------------------

  const handleChatScroll = () => {

    const container = chatAreaRef.current;

    if (!container) return;

    const distanceFromBottom =
      container.scrollHeight -
      container.scrollTop -
      container.clientHeight;

    // Consider the user at the bottom if within 100 pixels.
    isNearBottomRef.current = distanceFromBottom < 100;

  };


  useEffect(() => {

    // Do not force scrolling if the user has scrolled upward.
    if (!isNearBottomRef.current) return;

    const container = chatAreaRef.current;

    if (!container) return;

    container.scrollTop = container.scrollHeight;

  }, [messages, loading]);


  // -------------------------------------
  // START NEW CHAT
  // -------------------------------------

  const startNewChat = () => {

    isNearBottomRef.current = true;

    setThreadId(`thread-${Date.now()}`);

    setQuestion("");
    setAttachedFile(null);
    setUploadStatus("");

    setAttachmentMenuOpen(false);
    setRenamingChatId(null);
    setSidebarOpen(false);

    setHistoryError("");
  };


  // -------------------------------------
  // LOAD EXISTING CHAT
  // -------------------------------------

  const loadChat = async (selectedThreadId) => {

    isNearBottomRef.current = true;

    setThreadId(selectedThreadId);

    setQuestion("");
    setAttachedFile(null);
    setUploadStatus("");

    setAttachmentMenuOpen(false);
    setSidebarOpen(false);

    setHistoryError("");

    try {

      const response = await axios.get(
        `${API_URL}/chats/${encodeURIComponent(selectedThreadId)}`
      );

      const savedMessages = (response.data.messages || []).map(message => ({
        role: message.role,
        content: message.content,
        attachment: message.attachment || null
      }));

      setMessagesByThread(previous => {

        const existingMessages = previous[selectedThreadId] || [];

        if (
          generatingThreadsRef.current.has(selectedThreadId) &&
          existingMessages.length > savedMessages.length
        ) {
          return previous;
        }

        return {
          ...previous,
          [selectedThreadId]: savedMessages
        };

      });

    } catch (err) {

      setHistoryError(
        err.response?.data?.detail ||
        "Unable to open this conversation."
      );

    }
  };


  // -------------------------------------
  // RENAME CHAT
  // -------------------------------------

  const beginRename = (chat, event) => {

    event.stopPropagation();

    setRenamingChatId(chat.thread_id);
    setRenameValue(chat.title || "");
  };


  const cancelRename = () => {

    setRenamingChatId(null);
    setRenameValue("");
  };


  const saveRename = async (chatId, event) => {

    event.preventDefault();
    event.stopPropagation();

    const title = renameValue.trim();

    if (!title) return;

    try {

      await axios.patch(
        `${API_URL}/chats/${encodeURIComponent(chatId)}`,
        { title }
      );

      setRenamingChatId(null);
      setRenameValue("");

      await refreshChats();

    } catch (err) {

      setHistoryError(
        err.response?.data?.detail ||
        "Unable to rename this conversation."
      );

    }
  };


  // -------------------------------------
  // DELETE CHAT
  // -------------------------------------

  const deleteChat = async (chat, event) => {

    event.stopPropagation();

    const confirmed = window.confirm(
      `Delete "${chat.title}"? This action cannot be undone.`
    );

    if (!confirmed) return;

    try {

      await axios.delete(
        `${API_URL}/chats/${encodeURIComponent(chat.thread_id)}`
      );

      if (threadId === chat.thread_id) {

        isNearBottomRef.current = true;

        setThreadId(`thread-${Date.now()}`);

        setQuestion("");
        setAttachedFile(null);
        setUploadStatus("");

      }

      setMessagesByThread(previous => {

        const updated = { ...previous };

        delete updated[chat.thread_id];

        return updated;

      });

      setErrorsByThread(previous => {

        const updated = { ...previous };

        delete updated[chat.thread_id];

        return updated;

      });

      await refreshChats();

    } catch (err) {

      setHistoryError(
        err.response?.data?.detail ||
        "Unable to delete this conversation."
      );

    }
  };


  // -------------------------------------
  // FILE UPLOAD
  // -------------------------------------

  const handleFileSelection = async (event) => {

    const file = event.target.files?.[0];

    event.target.value = "";

    if (!file) return;

    setThreadError(threadId, "");

    const extension = file.name.split(".").pop().toLowerCase();

const allowedExtensions = [
  "pdf",
  "txt",
  "md",
  "csv",
  "doc",
  "docx",
  "xls",
  "xlsx",
  "ppt",
  "pptx",
  "jpg",
  "jpeg",
  "png",
];

if (!allowedExtensions.includes(extension)) {

  setThreadError(
    threadId,
    "Unsupported file format. Please upload PDF, TXT, MD, CSV, DOC, DOCX, XLS, XLSX, PPT, PPTX, JPG, JPEG, or PNG."
  );

  return;
}

    if (file.size > MAX_FILE_SIZE) {

      setThreadError(
        threadId,
        "File size exceeds the 25 MB upload limit."
      );

      return;
    }

    const formData = new FormData();

    formData.append("file", file);

    setUploading(true);

    setAttachmentMenuOpen(false);

    setUploadStatus(`Uploading ${file.name}...`);

    try {

      const response = await axios.post(
        `${API_URL}/upload`,
        formData
      );

      setAttachedFile({
        name: file.name,
        chunks: response.data.chunks_processed
      });

      setUploadStatus(`${file.name} uploaded successfully.`);

    } catch (err) {

      setThreadError(
        threadId,
        err.response?.data?.detail ||
        "File upload failed. Please check that the backend is running."
      );

      setUploadStatus("");

    } finally {

      setUploading(false);

    }
  };


  const removeAttachment = () => {

    setAttachedFile(null);

    setUploadStatus(
      "Attachment removed from this message composer."
    );
  };


  // -------------------------------------
  // SSE EVENT PROCESSOR
  // -------------------------------------

  const processStreamEvent = (
    eventData,
    requestThreadId,
    streamId
  ) => {

    if (!eventData) return false;

    let event;

    try {

      event = JSON.parse(eventData);

    } catch {

      console.error("Invalid SSE event:", eventData);

      return false;
    }

    if (typeof event.token === "string" && event.token.length > 0) {

      setMessagesByThread(previous => {

        const threadMessages = [
          ...(previous[requestThreadId] || [])
        ];

        const messageIndex = threadMessages.findIndex(
          message => message.streamId === streamId
        );

        if (messageIndex !== -1) {

          threadMessages[messageIndex] = {
            ...threadMessages[messageIndex],
            content:
              (threadMessages[messageIndex].content || "") +
              event.token
          };

        }

        return {
          ...previous,
          [requestThreadId]: threadMessages
        };

      });

    }

    if (event.error) {

      throw new Error(event.error);

    }

    if (event.cancelled === true) {

      updateStreamMessage(
        requestThreadId,
        streamId,
        { stopped: true }
      );

      return true;
    }

    return event.done === true;
  };


  // -------------------------------------
  // STOP GENERATION
  // -------------------------------------

  const stopGeneration = async (requestThreadId) => {

    const activeRequest = activeRequestsRef.current[requestThreadId];

    if (!activeRequest) {
      return;
    }

    const {
      controller,
      streamId
    } = activeRequest;

    if (activeRequest.stopping) {
      return;
    }

    activeRequest.stopping = true;

    try {

      await fetch(
        `${API_URL}/chat/cancel/${encodeURIComponent(requestThreadId)}`,
        {
          method: "POST"
        }
      );

    } catch (err) {

      console.error(
        "Could not send cancellation request:",
        err
      );

    } finally {

      controller.abort();

      updateStreamMessage(
        requestThreadId,
        streamId,
        { stopped: true }
      );

    }

  };


  // -------------------------------------
  // SEND MESSAGE WITH REAL-TIME STREAMING
  // -------------------------------------

  const sendMessage = async (event) => {

    event.preventDefault();

    const trimmedQuestion = question.trim();

    const finalQuestion =
      trimmedQuestion ||
      (attachedFile
        ? `Please summarize the uploaded document: ${attachedFile.name}`
        : "");

    const requestThreadId = threadId;

    if (
      !finalQuestion ||
      generatingThreadsRef.current.has(requestThreadId) ||
      uploading
    ) {
      return;
    }

    const streamId =
      `stream-${Date.now()}-${Math.random().toString(36).slice(2)}`;

    const controller = new AbortController();

    const userMessage = {
      role: "user",
      content: trimmedQuestion,
      attachment: attachedFile?.name || null
    };

    const assistantMessage = {
      role: "assistant",
      content: "",
      streamId,
      stopped: false
    };

    activeRequestsRef.current[requestThreadId] = {
      controller,
      streamId,
      stopping: false
    };

    setMessagesByThread(previous => ({

      ...previous,

      [requestThreadId]: [
        ...(previous[requestThreadId] || []),
        userMessage,
        assistantMessage
      ]

    }));

    setQuestion("");

    setThreadError(requestThreadId, "");

    setAttachedFile(null);

    setUploadStatus("");

    // New messages should follow the response until the user scrolls up.
    isNearBottomRef.current = true;

    setThreadGenerating(requestThreadId, true);

    try {

      const response = await fetch(
        `${API_URL}/chat/stream`,
        {
          method: "POST",

          headers: {
            "Content-Type": "application/json",
            "Accept": "text/event-stream"
          },

          body: JSON.stringify({
            question: finalQuestion,
            thread_id: requestThreadId
          }),

          signal: controller.signal
        }
      );

      if (!response.ok) {

        let errorMessage = "Unable to generate an AI response.";

        try {

          const errorData = await response.json();

          errorMessage =
            errorData.detail || errorMessage;

        } catch {
          // Keep the default error message.
        }

        throw new Error(errorMessage);
      }

      if (!response.body) {

        throw new Error(
          "Your browser does not support response streaming."
        );
      }

      const reader = response.body.getReader();

      const decoder = new TextDecoder("utf-8");

      let buffer = "";

      let streamCompleted = false;

      while (true) {

        const { value, done } = await reader.read();

        if (done) break;

        buffer += decoder.decode(value, {
          stream: true
        });

        const events = buffer.split(/\r?\n\r?\n/);

        buffer = events.pop() || "";

        for (const rawEvent of events) {

          const dataLines = rawEvent
            .split(/\r?\n/)
            .filter(line => line.startsWith("data:"))
            .map(line => line.slice(5).trimStart());

          if (dataLines.length === 0) continue;

          const eventData = dataLines.join("\n");

          const completed = processStreamEvent(
            eventData,
            requestThreadId,
            streamId
          );

          if (completed) {
            streamCompleted = true;
          }

        }

      }

      buffer += decoder.decode();

      if (buffer.trim()) {

        const dataLines = buffer
          .split(/\r?\n/)
          .filter(line => line.startsWith("data:"))
          .map(line => line.slice(5).trimStart());

        if (dataLines.length > 0) {

          const completed = processStreamEvent(
            dataLines.join("\n"),
            requestThreadId,
            streamId
          );

          if (completed) {
            streamCompleted = true;
          }

        }

      }

      if (!streamCompleted) {

        throw new Error(
          "The AI response stream ended unexpectedly."
        );

      }

    } catch (err) {

      if (err.name === "AbortError") {

        updateStreamMessage(
          requestThreadId,
          streamId,
          { stopped: true }
        );

      } else {

        console.error("Streaming error:", err);

        setThreadError(
          requestThreadId,
          err.message ||
          "Unable to connect to the AI server. Please check that FastAPI is running."
        );

      }

    } finally {

      if (
        activeRequestsRef.current[requestThreadId]?.controller === controller
      ) {

        delete activeRequestsRef.current[requestThreadId];

      }

      setThreadGenerating(requestThreadId, false);

      refreshChats();

    }

  };


  // -------------------------------------
  // INPUT KEYBOARD HANDLING
  // -------------------------------------

  const handleQuestionKeyDown = (event) => {

    // Enter sends the message.
    // Shift + Enter keeps the default textarea newline behaviour.
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {

      event.preventDefault();

      if (
        !loading && 
        !uploading &&
        ( 
        question.trim()|| 
        attachedFile
      ) 
      ){
        sendMessage(event);
      }

    }

  };


  // -------------------------------------
  // RENDER
  // -------------------------------------

  return (

    <div className="app-container" data-theme={theme}>

      {/* SIDEBAR */}

      <aside className={`sidebar ${sidebarOpen ? "open" : "closed"}`}>

        <div className="brand">

          <div className="brand-icon">
            <Bot size={25} />
          </div>

          <div>
            <h2>Lura.AI</h2>
            <span>Your AI Assistant</span>
          </div>

        </div>


        <button
          className="new-chat-button"
          onClick={startNewChat}
        >
          <Plus size={19} />
          New conversation
        </button>


        <div className="sidebar-section">

          <p className="section-label">WORKSPACE</p>

          <div className="sidebar-item active">
            <MessageSquare size={18} />
            <span>AI Assistant</span>
          </div>

          <div className="sidebar-item">
            <ShieldCheck size={18} />
            <span>Enterprise Knowledge</span>
          </div>

        </div>


        {/* RECENT CHATS */}

        <div className="recent-chats-section">

          <div className="recent-chats-heading">

            <p className="section-label">RECENT CHATS</p>

            <button
              type="button"
              title="Refresh recent chats"
              onClick={refreshChats}
              disabled={historyLoading}
            >
              <RefreshCw
                size={14}
                className={historyLoading ? "spin" : ""}
              />
            </button>

          </div>


          {historyError && (
            <p className="history-error">
              {historyError}
            </p>
          )}


          {historyLoading && recentChats.length === 0 && (
            <p className="history-empty">
              Loading conversations...
            </p>
          )}


          {!historyLoading && recentChats.length === 0 && (
            <p className="history-empty">
              Your conversations will appear here.
            </p>
          )}


          <div className="recent-chat-list">

            {recentChats.map(chat => (

              <div
                className={`recent-chat-item ${
                  threadId === chat.thread_id ? "selected" : ""
                }`}
                key={chat.thread_id}
                onClick={() => loadChat(chat.thread_id)}
                role="button"
                tabIndex={0}
                onKeyDown={event => {
                  if (event.key === "Enter") {
                    loadChat(chat.thread_id);
                  }
                }}
              >

                <MessageSquare
                  size={15}
                  className="recent-chat-icon"
                />


                {renamingChatId === chat.thread_id ? (

                  <form
                    className="rename-chat-form"
                    onClick={event => event.stopPropagation()}
                    onSubmit={event => saveRename(chat.thread_id, event)}
                  >

                    <input
                      autoFocus
                      value={renameValue}
                      onChange={event => setRenameValue(event.target.value)}
                      onKeyDown={event => {
                        if (event.key === "Escape") {
                          cancelRename();
                        }
                      }}
                    />

                    <button type="submit" title="Save title">
                      <Check size={14} />
                    </button>

                    <button
                      type="button"
                      title="Cancel"
                      onClick={cancelRename}
                    >
                      <X size={14} />
                    </button>

                  </form>

                ) : (

                  <>

                    <span
                      className="recent-chat-title"
                      title={chat.title}
                    >
                      {chat.title || "Untitled conversation"}
                    </span>


                    <div className="recent-chat-actions">

                      <button
                        type="button"
                        title="Rename conversation"
                        onClick={event => beginRename(chat, event)}
                      >
                        <Pencil size={13} />
                      </button>

                      <button
                        type="button"
                        title="Delete conversation"
                        onClick={event => deleteChat(chat, event)}
                      >
                        <Trash2 size={13} />
                      </button>

                    </div>

                  </>

                )}

              </div>

            ))}

          </div>

        </div>


        {/* DOCUMENT MANAGEMENT */}

        <div className="document-management">

          <div className="document-section-header">

            <h3>Documents</h3>

            <button
              type="button"
              title="Refresh documents"
              onClick={fetchDocuments}
            >
              <RefreshCw size={14} />
            </button>

          </div>

          <button
            type="button"
            className="load-documents-button"
            onClick={fetchDocuments}
            disabled={documentsLoading}
          >
            {documentsLoading ? "Loading..." : "Manage Documents"}
          </button>

          {documentsError && (
            <p className="document-error">
              {documentsError}
            </p>
          )}

          {!documentsLoading && documents.length === 0 && !documentsError && (
            <p className="empty-documents">
              No documents loaded.
            </p>
          )}

          <div className="document-list">

            {documents.map(document => (

              <div
                className="document-item"
                key={document.document_id}
              >

                <div className="document-info">

                  <FileText size={16} />

                  <div>
                    <span title={document.filename}>
                      {document.filename}
                    </span>

                    <small>
                      {document.file_type?.toUpperCase()} · {document.chunks_count} chunks
                    </small>
                  </div>

                </div>

                <button
                  type="button"
                  className="delete-document-button"
                  title={`Delete ${document.filename}`}
                  disabled={deletingDocumentId === document.document_id}
                  onClick={() => handleDeleteDocument(document)}
                >
                  {deletingDocumentId === document.document_id
                    ? "..."
                    : <Trash2 size={14} />}
                </button>

              </div>

            ))}

          </div>

        </div>

        {/* SIDEBAR STATUS */}

        <div className="sidebar-bottom">

          <div className="status-dot"></div>

          <div>
            <strong>Local AI Engine</strong>
            <span>Ollama connected through API</span>
          </div>

        </div>

      </aside>


      {/* MAIN CONTENT */}

      <main className="main-content">


        {/* TOPBAR */}

        <header className="topbar">

          <div className="topbar-left">

            <button
              className="icon-button mobile-menu"
              onClick={() => setSidebarOpen(!sidebarOpen)}
              aria-label="Toggle sidebar"
            >
              <Menu size={21} />
            </button>

            <div>
              <h3>AI Knowledge Assistant</h3>
              <span>Enterprise intelligence workspace</span>
            </div>

          </div>


          <div className="connection-status">

            <span className="online-dot"></span>
            System ready

          </div>

          <button
            className="theme-toggle-button"
            type="button"
            onClick={toggleTheme}
            aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
          >
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}
            <span>{theme === "dark" ? "Light mode" : "Dark mode"}</span>
          </button>

        </header>





                    {/* CHAT AREA */}

        <section
          className="chat-area"
          ref={chatAreaRef}
          onScroll={handleChatScroll}
        >

          {messages.length === 0 ? (

            <div className="welcome-screen">

              <div className="welcome-icon">
                <Sparkles size={31} />
              </div>

              <p className="welcome-tag">
                MEET LURA.AI
              </p>

              <h1>
                How can I help
                <br />
                <span>you today?</span>
              </h1>

              <p className="welcome-description">
                Your intelligent assistant for learning, research,
                programming, problem-solving, and much more.
              </p>

              <div className="suggestion-grid">

                <button
                  onClick={() => setQuestion(
                    "Explain photosynthesis step by step in simple language with examples."
                  )}
                >
                  <Sparkles size={18} />
                  <span>
                    <strong>Learn anything</strong>
                    <small>Understand topics with simple explanations</small>
                  </span>
                </button>

                <button
                  onClick={() => setQuestion(
                    "Help me prepare for my upcoming exams. Create a study plan and explain how to study each subject effectively."
                  )}
                >
                  <MessageSquare size={18} />
                  <span>
                    <strong>Exam preparation</strong>
                    <small>Study plans, topics, and practice questions</small>
                  </span>
                </button>

                <button
                  onClick={() => setQuestion(
                    "Teach me Python programming from the basics with examples and exercises."
                  )}
                >
                  <Sparkles size={18} />
                  <span>
                    <strong>Programming & coding</strong>
                    <small>Learn, write, and debug code</small>
                  </span>
                </button>

                <button
                  onClick={() => setQuestion(
                    "Recommend five excellent books for improving general knowledge and explain what each book teaches."
                  )}
                >
                  <MessageSquare size={18} />
                  <span>
                    <strong>General knowledge</strong>
                    <small>Discover books, science, history, and more</small>
                  </span>
                </button>

                <button
                  onClick={() => setQuestion(
                    "What are the latest developments in artificial intelligence? Include reliable clickable sources."
                  )}
                >
                  <Sparkles size={18} />
                  <span>
                    <strong>Research & discovery</strong>
                    <small>Explore current information and discoveries</small>
                  </span>
                </button>

                <button
                  onClick={() => setQuestion(
                    "Summarize my uploaded company documents and explain their important points."
                  )}
                >
                  <ShieldCheck size={18} />
                  <span>
                    <strong>Company knowledge</strong>
                    <small>Explore policies and uploaded documents</small>
                  </span>
                </button>

              </div>

            </div>

          ) : (

            <div className="messages-container">

              {messages.map((message, index) => (

                <div
                  className={`message-row ${message.role}`}
                  key={message.streamId || index}
                >

                  <div className="message-avatar">

                    {message.role === "assistant" ? (
                      <Bot size={20} />
                    ) : (
                      <User size={20} />
                    )}

                  </div>

                  <div className="message-content">

                    <strong>
                      {message.role === "assistant"
                        ? "Lura.AI"
                        : "You"}
                    </strong>

                    {message.attachment && (

                      <div className="message-attachment">
                        <FileText size={15} />
                        {message.attachment}
                      </div>

                    )}

                    {message.role === "assistant" ? (

                      message.content ? (

                        <AssistantMarkdown content={message.content} />

                      ) : (

                        <p className="thinking">

                          {message.stopped ? (
                            "Generation stopped."
                          ) : (
                            <>
                              <LoaderCircle
                                size={16}
                                className="spin"
                              />
                              Thinking and processing your request...
                            </>
                          )}

                        </p>

                      )

                    ) : (

                      <p>{message.content}</p>

                    )}

                    {message.role === "assistant" &&
                      message.stopped &&
                      message.content && (
                        <p className="stopped-label">
                          <Square size={11} />
                          Generation stopped
                        </p>
                      )}

                  </div>

                </div>

              ))}

              <div ref={messagesEndRef} />

            </div>

          )}

          {error && (
            <div className="error-message">
              {error}
            </div>
          )}

        </section>



        {/* CHAT INPUT */}

        <footer className="chat-footer">


          {uploadStatus && (

            <div className="upload-status">

              {uploading && (
                <LoaderCircle size={15} className="spin" />
              )}

              {uploadStatus}

            </div>

          )}


          {attachedFile && (

            <div className="attachment-preview">

              <FileText size={19} />

              <div className="attachment-details">

                <strong>{attachedFile.name}</strong>

                <small>
                  Uploaded Â· {attachedFile.chunks} chunks processed
                </small>

              </div>

              <button
                type="button"
                onClick={removeAttachment}
                aria-label="Remove attachment from composer"
                title="Remove attachment"
              >
                <X size={17} />
              </button>

            </div>

          )}


          <form
            className="input-container"
            onSubmit={sendMessage}
          >


            {/* ATTACHMENT MENU */}

            <div className="attachment-menu-container">

              <button
                type="button"
                className="add-files-button"
                onClick={() => setAttachmentMenuOpen(!attachmentMenuOpen)}
                disabled={uploading || loading}
              >
                <Plus size={19} />
                <span>Add files and more</span>
              </button>


              {attachmentMenuOpen && (

                <div className="attachment-menu">

                  <button
                    type="button"
                    onClick={() => fileInputRef.current?.click()}
                  >
                    <Paperclip size={18} />

                    <span>
                      <strong>Upload files</strong>
                      <small>Add files and more</small>
                    </span>
                  </button>

                </div>

              )}


              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.txt,.md,.csv,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.jpg,.jpeg,.png,application/pdf,text/plain,text/markdown,text/csv,image/jpeg,image/png"                onChange={handleFileSelection}
                hidden
              />

            </div>


            {/* MULTILINE QUESTION INPUT */}

            <textarea
              className="question-input"
              placeholder="Ask anything about your knowledge..."
              value={question}
              onChange={event => setQuestion(event.target.value)}
              onKeyDown={handleQuestionKeyDown}
              disabled={loading || uploading}
              rows={1}
            />


            {/* SEND OR STOP BUTTON */}

            {loading ? (

              <button
                type="button"
                className="stop-generation-button"
                onClick={() => stopGeneration(threadId)}
                aria-label="Stop generating response"
                title="Stop generating"
              >
                <Square size={17} />
                <span>Stop</span>
              </button>

            ) : (

              <button
                type="submit"
                disabled={(!question.trim() && !attachedFile) || uploading}
                aria-label="Send message"
              >
                <Send size={19} />
              </button>

            )}

          </form>


          <p className="footer-note">

            <ShieldCheck size={13} />

            Powered by local AI Â· Your conversation uses a persistent session ID

          </p>

        </footer>

      </main>

    </div>

  );
}

export default App;
