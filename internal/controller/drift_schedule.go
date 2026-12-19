package controller

import (
	"fmt"
	"strings"
	"time"
	_ "time/tzdata" // Keep named zones available in the controller image.

	api "github.com/iacstack/iac-stack-controller/api/v1alpha1"
	"github.com/robfig/cron/v3"
)

const minute = time.Minute

var fiveFieldCron = cron.NewParser(cron.Minute | cron.Hour | cron.Dom | cron.Month | cron.Dow)

type driftSchedule struct {
	interval time.Duration
	calendar cron.Schedule
}

func newDriftSchedule(interval string, calendar *api.DriftCheckSchedule) (driftSchedule, error) {
	if calendar == nil {
		if interval == "" {
			return driftSchedule{}, nil
		}
		delay, err := duration(interval)
		return driftSchedule{interval: delay}, err
	}
	if interval != "" {
		return driftSchedule{}, fmt.Errorf("configure either driftCheckInterval or driftCheckSchedule, not both")
	}
	fields := strings.Fields(calendar.Cron)
	if len(fields) != 5 || strings.Contains(calendar.Cron, "=") {
		return driftSchedule{}, fmt.Errorf("driftCheckSchedule.cron must contain five cron fields and no embedded timezone")
	}
	tz := calendar.TimeZone
	if tz == "" || tz == "Local" || strings.ContainsAny(tz, " \t\r\n") {
		return driftSchedule{}, fmt.Errorf("driftCheckSchedule.timeZone must name an IANA time zone")
	}
	if _, err := time.LoadLocation(tz); err != nil {
		return driftSchedule{}, fmt.Errorf("driftCheckSchedule.timeZone is not an available IANA time zone: %w", err)
	}
	schedule, err := fiveFieldCron.Parse("CRON_TZ=" + tz + " " + strings.Join(fields, " "))
	if err != nil {
		return driftSchedule{}, fmt.Errorf("invalid driftCheckSchedule.cron: %w", err)
	}
	return driftSchedule{calendar: schedule}, nil
}

// driftDue accepts only the current cron minute, never backfills missed
// minutes. Persisted execution completion prevents replay of an occurrence
// that has already completed, including after a controller restart.
func (s driftSchedule) driftDue(finished, now time.Time) (due bool, wait time.Duration) {
	if s.calendar == nil {
		if s.interval == 0 {
			return false, 0
		}
		wait := finished.Add(s.interval).Sub(now)
		return wait <= 0, max(wait, 0)
	}
	slot := now.Truncate(minute)
	if finished.Before(slot) && s.calendar.Next(slot.Add(-minute)).Equal(slot) {
		return true, 0
	}
	if next := s.calendar.Next(now); !next.IsZero() {
		return false, next.Sub(now)
	}
	return false, 0
}
