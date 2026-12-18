"use client";

import { Component, type ReactNode } from "react";
import { Button } from "@/components/Button";
import { Icon } from "@/components/ui/Icon";

interface ErrorBoundaryProps {
  children: ReactNode;
  title?: string;
}

interface ErrorBoundaryState {
  hasError: boolean;
  message: string;
}

export class ErrorBoundary extends Component<
  ErrorBoundaryProps,
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = {
    hasError: false,
    message: "",
  };

  static getDerivedStateFromError(error: Error): ErrorBoundaryState {
    return {
      hasError: true,
      message: error.message || "Unexpected rendering error.",
    };
  }

  handleRetry = (): void => {
    this.setState({ hasError: false, message: "" });
  };

  render() {
    if (this.state.hasError) {
      return (
        <div
          role="alert"
          className="rounded-[var(--pr-radius-lg)] border border-[var(--pr-signal-phantom-border)] bg-[var(--pr-signal-phantom-bg)] p-5"
        >
          <div className="flex items-start gap-3">
            <Icon
              name="shield-alert"
              size={20}
              className="mt-0.5 text-[var(--pr-signal-phantom-fg)]"
            />
            <div className="flex-1 space-y-2">
              <h2 className="text-base font-semibold text-[var(--pr-signal-phantom-fg)]">
                {this.props.title ?? "Unable to render shelf view"}
              </h2>
              <p className="text-sm text-[var(--pr-text-primary)]">
                {this.state.message}
              </p>
              <Button variant="secondary" size="sm" onClick={this.handleRetry}>
                <Icon name="refresh" size={14} />
                Retry view
              </Button>
            </div>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
