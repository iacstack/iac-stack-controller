package controller

import "testing"

func TestDriftMonitoringConfigured(t *testing.T) {
	_, s := fixture(t)
	for _, v := range []struct {
		rec            M
		enabled, known bool
	}{
		{M{}, false, true},
		{M{"mode": "OnDemand"}, false, true},
		{M{"mode": "OnDemand", "driftCheckInterval": "10m"}, false, false},
		{M{"driftCheckMode": "ReadOnly", "driftCheckInterval": "5m"}, true, true},
		{M{"driftCheckMode": "ReadOnly"}, false, true},
		{M{"mode": "OnDemand", "driftCheckMode": "ReadOnly"}, false, false},
		{M{"driftCheckMode": "Unchecked"}, false, false},
		{M{"mode": "Continuous", "driftCheckInterval": "5m"}, true, true},
		{M{"driftCheckSchedule": M{"cron": "0 0 * * *", "timeZone": "America/Sao_Paulo"}}, true, true},
		{M{"driftCheckSchedule": M{"cron": "0 0 * * *", "timeZone": "invalid"}}, false, false},
		{M{"driftCheckInterval": "2h", "driftCheckSchedule": M{"cron": "0 0 * * *", "timeZone": "UTC"}}, false, false},
		{M{"driftCheckInterval": "bad"}, false, false},
		{M{"mode": "unknown"}, false, false},
	} {
		for _, suspended := range []bool{false, true} {
			obj(s.Object["spec"])["suspend"] = suspended
			obj(s.Object["spec"])["reconciliation"] = v.rec
			s.Object["status"] = M{"observedGeneration": int64(99)}
			got, known := DriftMonitoringConfigured(s)
			if got != v.enabled || known != v.known {
				t.Fatalf("%v: %t %t", v, got, known)
			}
		}
	}
	delete(s.Object, "spec")
	if _, known := DriftMonitoringConfigured(s); known {
		t.Fatal("invalid definition treated as disabled")
	}
}
