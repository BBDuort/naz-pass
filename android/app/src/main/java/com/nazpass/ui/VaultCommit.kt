package com.nazpass.ui

import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.CancellationException

private enum class CommitPhase { Pending, Committing, Cancelled }

internal class VaultCommit(private val rotating: Boolean) {
    private val phase = AtomicReference(CommitPhase.Pending)
    val operation get() = if (rotating) Ui.changeOperation else Ui.saveOperation

    fun begin() {
        if (!phase.compareAndSet(CommitPhase.Pending, CommitPhase.Committing)) throw CancellationException()
    }

    fun cancelPending(): Boolean =
        phase.compareAndSet(CommitPhase.Pending, CommitPhase.Cancelled)

    fun outcome(minutes: Int?, failure: Throwable?): SessionNotice {
        val unverified = failure is UnverifiedDocumentWrite
        val message = if (rotating) {
            if (minutes != null) {
                when {
                    failure == null -> Ui.timedOutRotated(minutes)
                    unverified -> Ui.timedOutRotationUnverified(minutes)
                    else -> Ui.timedOutRotationFailed(minutes)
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
            "${lockMessage(minutes)} $result"
        }
        return SessionNotice(message, if (failure == null) NoticeSeverity.Success else NoticeSeverity.Error)
    }

    fun finishing(minutes: Int?): String =
        if (rotating) {
            if (minutes != null) Ui.timedOutRotating(minutes) else Ui.lockedRotating
        } else Ui.finishing(lockMessage(minutes))
}

internal fun lockMessage(minutes: Int?) = if (minutes != null) Ui.timedOut(minutes) else Ui.locked
