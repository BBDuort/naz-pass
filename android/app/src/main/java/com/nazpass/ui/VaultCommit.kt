package com.nazpass.ui

import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.CancellationException

private enum class CommitPhase { Pending, Committing, Cancelled }

internal class VaultCommit(private val rotating: Boolean) {
    private val phase = AtomicReference(CommitPhase.Pending)
    val operation get() = if (rotating) "Key 1 change" else "Vault save"

    fun begin() {
        if (!phase.compareAndSet(CommitPhase.Pending, CommitPhase.Committing)) throw CancellationException()
    }

    fun cancelPending(): Boolean =
        phase.compareAndSet(CommitPhase.Pending, CommitPhase.Cancelled)

    fun outcome(timedOut: Boolean, failure: Throwable?): SessionNotice {
        val unverified = failure is UnverifiedDocumentWrite
        val message = if (rotating) {
            if (timedOut) {
                when {
                    failure == null -> Ui.timedOutRotated
                    unverified -> Ui.timedOutRotationUnverified
                    else -> Ui.timedOutRotationFailed
                }
            } else {
                when {
                    failure == null -> Ui.lockedRotated
                    unverified -> Ui.lockedRotationUnverified
                    else -> Ui.lockedRotationFailed
                }
            }
        } else {
            val result = when {
                failure == null -> Ui.vaultSaved
                unverified -> Ui.saveUnverified
                else -> Ui.saveFailed
            }
            "${lockMessage(timedOut)} $result"
        }
        return SessionNotice(message, if (failure == null) NoticeSeverity.Success else NoticeSeverity.Error)
    }

    fun finishing(timedOut: Boolean): String =
        if (rotating) {
            if (timedOut) Ui.timedOutRotating else Ui.lockedRotating
        } else "${lockMessage(timedOut)} Vault save is finishing."
}

internal fun lockMessage(timedOut: Boolean) = if (timedOut) Ui.timedOut else Ui.locked
