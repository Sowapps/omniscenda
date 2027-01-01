"""Small, offline cases. No commercial model, live queue, real signal or wait."""
import json
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import knowledge_stats as stats
import knowledge_watch as watch

BASE = 1798768800  # 2027-01-01 03:00 in Paris


def row(key, begin, end, status="delivered", **extra):
    return dict(id=key, title=key, status=status, started=BASE + begin, updated=BASE + end, **extra)


def analyze(*rows, now=7200, live=True, samples=()):
    return stats.analyze(rows, samples, BASE + now, BASE, live)


class Stats(unittest.TestCase):
    def test_discovery_retry_with_a_measure_does_not_erase_a_prior_gap(self):
        import acquisition_report as report
        import title_acquisition as worker
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            gap = worker.discovery_cost({}, dict(requests=1))
            retry = worker.discovery_cost(gap, dict(requests=1,total_tokens=5000))
            for name in ("outline", "outline-review"):
                (path/(name+".json")).write_text(json.dumps(retry))
            (path/"delivery-usage.json").write_text(json.dumps(dict(tokens=3000,unmeasured=1)))
            stages = report.partial_stages(path)
            self.assertEqual(stages, ["outline","outline-review","delivery-usage"])
            outcome = stats.metrics([row("trial",0,10,tokens=8000,partialStages=stages)], [])
            self.assertIsNone(outcome["tokensMean"])
            self.assertEqual(outcome["tokenRecords"], 0)

    def test_campaign_measures_only_confirmed_distinct_subjects_and_known_costs(self):
        old = row('r', 0, 40, article='one', verified=True, tokens=55, deliveryAttempt=None)
        new = row('n', 55, 85, article='two', verified=True, tokens=15, deliveryAttempt=dict(cpuSeconds=2.2,read_bytes=0))
        pending = row('w', 95, 105, article='wait', verified=False, tokens=333)
        report = dict(name='example', started=BASE, status='supplied', recoveries=['r'], authorized=4,
                      rows=[old, new, pending, dict(new,id='duplicate')], remainingWaves=0, queueCounts={'delivered':4},
                      observedRemoteTip='remote', excluded=[])
        with tempfile.TemporaryDirectory() as d:
            data = stats.campaign_measures(report, Path(d), BASE+200)
        self.assertEqual(data['elapsed'],105)
        self.assertEqual(data['confirmed']['delivered'], 2)
        self.assertEqual(data['confirmed']['tokensTotal'],70)
        self.assertEqual(data['rollingHour']['count'],2)
        self.assertEqual(data['new']['finalAttempt']['read_bytes'], {'mean':0,'records':1})
        self.assertEqual(data['confirmed']['finalAttempt']['cpuSeconds'], {'mean':2.2,'records':1})
        self.assertEqual(data['recovered']['finalAttempt']['cpuSeconds'], {'mean':None,'records':0})
        self.assertIsNone(data['sharedLoadMean'])
        self.assertEqual(data['admissions']['slotSeconds'][0],{'unknown':105})
        report['rows'] = [dict(old, tokens=0),dict(new, missingTurns=1)]
        with tempfile.TemporaryDirectory() as d:
            incomplete = stats.campaign_measures(report, Path(d), BASE+200)['confirmed']
        self.assertEqual(incomplete['missingTokenRecords'],1)
        self.assertEqual(incomplete['partialTokenRecords'],1)
        self.assertEqual(incomplete['partialObservedTokens'],15)
        self.assertEqual(incomplete['tokenRecords'],0)
        self.assertIsNone(incomplete['tokensMean'])
        self.assertIsNone(incomplete['tokensTotal'])

    def test_worker_accounting_never_invents_missing_samples(self):
        import title_acquisition as worker
        with patch.object(worker,'worker_counters',return_value=dict(cpuSeconds=3.0,read_bytes=30)):
            self.assertEqual(worker.worker_cost(None),{})
            self.assertEqual(worker.worker_cost(dict(cpuSeconds=1.5,read_bytes=200,write_bytes=30)),{'cpuSeconds':1.5})
        with patch.object(worker.os,'times',side_effect=OSError), patch.object(Path,'read_text',side_effect=OSError):
            self.assertEqual(worker.worker_counters(),{})

    def test_namespace_without_pid_proof_only_reports_matching_pulses(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(stats.forge, "HOME", Path(directory)):
            stats.admissions.append(Path(directory), dict(at=BASE, service="one", limit=1, positions={"r":0},
                                    slots=["working"], eligible=0, future=0, queue={}))
            live = row("r", -10, 0, status="running", holder="one")
            observed = dict(active=None, writer=True, service=None)
            pulse = dict(writing=1, service="one", seen=BASE)
            result = stats.slot_report([live], observed, BASE+1, 1, pulse)
            self.assertIsNone(result["last"])
            self.assertEqual(result["slots"][0]["state"],"unknown")
            self.assertEqual(result["reportedSlots"][0]["title"], "r")
            self.assertEqual(result["reportedSlots"][2]["state"], "disabled")
            for change in (dict(stopped=True), dict(writing=0), dict(service="old"), dict(seen=0)):
                self.assertNotIn("reportedSlots", stats.slot_report([live], observed, BASE+1, 1, pulse|change))

    def test_disabled_slots_require_an_explicit_matching_ceiling(self):
        events = [dict(service="worker", at=t, slots=["working"], limit=1)
                  for t in (0, 30)]
        data = stats.admissions.intervals(events, 0, 35, 3, 30)
        self.assertEqual(data["slotSeconds"][2], {"disabled":30, "unknown":5})
        self.assertEqual(stats.admissions.places(events[0], 3), ["working","disabled","disabled"])
        self.assertEqual(stats.admissions.places(dict(events[0],limit=3), 3), ["working"])
        self.assertEqual(stats.admissions.places(dict(events[0],limit=0), 3), ["working"])

    def test_decisions_never_double_count_or_bridge_gaps(self):
        events = [dict(service="worker", at=t, slots=["working", "cpu", "cpu"], constraints=["cpu","disk"])
                  for t in (0, 30, 120)]
        events.extend([None, dict(service="next", at=140, slots=["empty"] * 3)])
        data = stats.admissions.intervals(events, 5, 151, 3, 30)
        self.assertEqual(data["slotSeconds"][1], {"cpu":25, "unknown":121})
        self.assertEqual(data["invalid"], 1)
        self.assertEqual(sum(sum(row.values()) for row in data["slotSeconds"]), 3 * 146)
        self.assertIsNone(stats.admissions.intervals(events, 0, 220, 3, 30)["last"])

    def test_live_and_absent_slot_evidence(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(stats.forge, "HOME", Path(directory)):
            stats.admissions.append(Path(directory), dict(at=BASE, service="one", positions={"q":1}, eligible=0, future=0, queue={},
                                    slots=["disk", "working", "disk"]))
            live = row("q", -10, 0, status="running", holder="one")
            observed = dict(active=1, writer=True, service="one")
            with patch.object(stats, "observation", return_value={"attempts":[{"stage":"review"}]}):
                result = stats.slot_report([live], observed, BASE+5, 1)
            self.assertEqual(result["slots"][1]["stage"], "review")
            self.assertEqual(result["slots"][1]["seconds"], 15)
            self.assertEqual(stats.slot_report([], observed, BASE+5, 1)["slots"][1]["state"], "unknown")
            stats.admissions.append(Path(directory), dict(at=BASE+5, service="one", positions={},
                                    slots=["empty"] * 3, primary="empty", eligible=0, future=0, queue={}))
            restarted = dict(active=0, writer=True, service="two")
            self.assertIsNone(stats.slot_report([], restarted, BASE+6, 1)["last"])
            queued = dict(id="x", at=BASE+5, status="queued", revision=1)
            self.assertIsNone(stats.slot_report([queued], dict(restarted,service="one"), BASE+6, 1)["last"])
            stats.admissions.append(Path(directory), dict(at=BASE+7, service="two", positions={},
                                    slots=["quota"]*3, primary="quota", eligible=1, future=0, queue={"x":1}))
            self.assertIsNone(stats.slot_report([], restarted, BASE+8, 1)["last"])
            self.assertIsNone(stats.slot_report([dict(queued,id="y")], restarted, BASE+8, 1)["last"])
            self.assertIsNone(stats.slot_report([dict(queued,revision=2)], restarted, BASE+8, 1)["last"])
            self.assertEqual(stats.slot_report([queued], restarted, BASE+8, 1)["slots"][1]["state"],"quota")

    def test_expired_quota_is_replaced_before_admission(self):
        with tempfile.TemporaryDirectory() as d:
            probe = Mock(return_value=dict(available=True, windows={"300":dict(used=3, renews=600)}))
            service = stats.Service(Path(d), probe=probe, exchange=Mock())
            service.model = dict(available=True, windows={"300":dict(used=99, renews=10)})
            service.refresh_model(10)
            self.assertEqual(service.model["windows"]["300"]["used"], 3)
            service.refresh_model(11)
            probe.assert_called_once()

    def test_peak_spans_clock_hours_and_excludes_left_boundary(self):
        data = analyze(row("one", 0, 100), row("two", 200, 3580), row("three", 300, 3700))
        self.assertEqual(data["rollingHour"]["count"], 2)

    def test_overlap_partial_and_cost(self):
        data = analyze(row("a", 0, 3000, tokens=120, seconds=2990), row("b", 300, 3300),
                       row("c", 3600, 6400, tokens=25), now=6500)
        self.assertEqual(len(data["byHour"]), 24)
        self.assertEqual(data["timeline"][0]["activeSeconds"], 3300)
        self.assertEqual(data["timeline"][0]["writerSeconds"], 6000)
        self.assertEqual(data["comparable"]["parallelMean"], 1.67)
        self.assertEqual(data["byHour"][3]["perHour"], 2)
        self.assertEqual(data["comparable"]["tokensMean"], 120)
        self.assertEqual(data["comparable"]["tokenRecords"], 1)
        self.assertIsNone(data["byHour"][4]["perHour"])
        self.assertEqual(data["allOutcomes"]["tokensTotal"], 145)

    def test_boundary_and_zero_output(self):
        data = analyze(row("a", 900, 3600))
        self.assertEqual(data["byHour"][3]["perHour"], 0)
        self.assertEqual(data["timeline"][1]["delivered"], 1)
        self.assertIsNone(data["byHour"][4]["perHour"])

    def test_separate_interruption_refusal_choice(self):
        counts = analyze(row("a", 1, 200, "interrupted", reason="time limit reached"),
                         row("b", 2, 20, "refused"), row("c", 3, 5, "choice"))["allOutcomes"]
        self.assertEqual([counts[k] for k in ("interrupted","refused","choices")], [1, 1, 1])
        self.assertEqual(counts["causes"]["time-limit"], 1)
        self.assertIsNone(counts["tokensMean"])

    def test_exclude_non_creations_and_duplicate_receipts(self):
        data = analyze(row("a", 0, 3100, complete=True), row("b", 1, 3100, move={"x":1}),
                       row("c", 0, 3400, article="same"), row("d", 0, 3000, article="same"))
        self.assertEqual(data["duplicateReceipts"], 1)
        self.assertEqual(data["allOutcomes"]["delivered"], 1)
        self.assertEqual(data["timeline"][0]["writerSeconds"], 3000)
        self.assertEqual(data["timeline"][0]["activeSeconds"], 3000)

    def test_idle_active_and_unknown_samples_without_receipts(self):
        samples = [dict(at=BASE, writer=True, active=a) for a in (2, 0, None)]
        record = analyze(samples=samples)["timeline"][0]
        self.assertIsNone(record["writerSeconds"])
        self.assertEqual(record["sampledParallelMean"], 1)
        self.assertEqual(record["unknownSamples"], 1)
        self.assertEqual(record["idleSamples"], 1)
        self.assertEqual(record["parallelSamples"], 2)

    def test_missing_writer_never_inflates_coverage(self):
        self.assertEqual(analyze(row("x", 0, 0, "running"), live=False)["timeline"], [])
        self.assertIsNone(analyze()["allOutcomes"]["diskWaitMean"])

    def test_forecast_half_hour_and_sparse_data(self):
        data = analyze(row("a", 0, 3300), row("b", 200, 3200))
        forecast = stats.projection(data, BASE + 1800, 3)
        self.assertEqual(forecast["until"], stats.local(BASE + 7200).isoformat())
        self.assertEqual(forecast["fallbackHours"], [4])
        self.assertEqual(forecast["sparseHours"], [3])
        self.assertIsNone(stats.projection(analyze(), BASE, 4))

    def test_queue_and_pulse_disagree(self):
        with patch.object(stats.Service, "store", return_value=[row("a", 0, 0, "running")]), \
             patch.object(stats.watch, "observe", return_value={"active": 3}), \
             patch.object(stats, "read_samples", return_value=([], 0)), patch.object(stats.time, "time", return_value=BASE+30):
            report = stats.snapshot(1)
        self.assertIsNone(report["current"]["active"])
        self.assertEqual(report["current"]["unconfirmed"], 1)
        self.assertIsNone(report["projection"])

    def test_clock_change(self):
        # The two 02:00 periods in Paris are different elapsed hours.
        first = int(stats.datetime.fromisoformat("2026-10-25T00:00:00+00:00").timestamp())
        events = [dict(id=str(i), status="delivered", started=first+i, updated=first+i+3300)
                  for i in (0, 3600)]
        info = stats.analyze(events, [], first+7200, first, True)
        self.assertEqual(info["byHour"][2]["hours"], 2)
        self.assertNotEqual(info["timeline"][0]["hour"], info["timeline"][1]["hour"])

    def test_partial_sample_and_pressure(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder) / "samples"
            data = [dict(at=BASE, disk=11, writer=False, result="OS started"),
                    dict(at=BASE+30, disk=0), dict(at=BASE+60, disk=None)]
            p.write_text("".join(json.dumps(s)+"\n" for s in data)+"{")
            samples, invalid = stats.read_samples(p, BASE, BASE+90)
        self.assertEqual(invalid, 1)
        result = analyze(samples=samples)["allOutcomes"]
        self.assertEqual((result["diskWaitMean"], result["diskSamples"], result["recoveries"]), (5.5, 2, 1))


class Continuity(unittest.TestCase):
    jobs = {"one":"Example", "two":"Other"}

    def test_boundaries(self):
        for jobs, paused, now, answer in (({},False,1,"drained"), (self.jobs,True,1,"paused"),
                                         (self.jobs,False,3,"expired"), ({"three":"Other"},False,1,"changed"),
                                         ({"one":"Other"},False,1,"changed")):
            self.assertEqual(watch.decision(self.jobs,jobs,paused,3,now,False),answer)

    def test_lock_and_fresh_pulse_required(self):
        for lock, seen, answer in [(False,999,None),(True,1,None),(True,999,2)]:
            with patch.object(watch.forge,"runs",return_value=lock), patch.object(watch.forge,"role_owner",return_value=4), patch.object(
                    watch.titles,"last_sign",return_value=dict(seen=seen,writing=2,pid=4)):
                self.assertEqual(watch.observe(1000)["active"],answer)

    def test_pulse_from_previous_process_is_unknown(self):
        with patch.object(watch.forge,"runs",return_value=True), patch.object(watch.forge,"role_owner",return_value=5), \
                patch.object(watch.titles,"last_sign",return_value=dict(seen=999,writing=2,pid=4)):
            self.assertIsNone(watch.observe(1000)["active"])

    def test_lost_launcher_releases_both_locks_before_service_work(self):
        self.check_lost_launcher(False)

    def test_confirmed_byte_without_pause_removal_cannot_start(self):
        self.check_lost_launcher(True)

    def check_lost_launcher(self, paused):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            marker = home / "stopped"
            if paused:
                marker.touch()
            cmd = [sys.executable, "-IB", str(watch.forge.APP / "bin/knowledge_service.py"),
                   "both", "--confirm-start", "--pause-marker", str(marker), "--home", folder]
            with patch.object(watch.forge, "HOME",home), subprocess.Popen(cmd, stdin=subprocess.PIPE) as child:
                for _ in range(100):
                    if watch.forge.holds_roles(child.pid):
                        break
                    watch.time.sleep(.05)
                self.assertTrue(watch.forge.holds_roles(child.pid))
                if paused:
                    child.stdin.write(b"1")
                    child.stdin.flush()
                child.stdin.close()
                self.assertEqual(child.wait(timeout=5),0)
                self.assertEqual(marker.exists(),paused)
                self.assertFalse(watch.forge.writer_locked())
                self.assertFalse((home / watch.titles.SIGN).exists())
                self.assertFalse((home / "service.pid").exists())

    def test_resume_keeps_marker_until_confirmation_is_flushed(self):
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder)
            marker = place / "stopped"
            marker.touch()
            with patch.multiple(watch.forge, PLACE=place, HOME=place, RESTS=marker), \
                    patch.object(watch.forge, "pace"), patch.object(watch.forge, "environment",return_value={}), \
                    patch.object(watch.forge, "holds_roles",return_value=True), \
                    patch.object(watch.forge.sp,"Popen") as launch:
                child = launch.return_value
                child.pid = 1
                child.poll.return_value = None
                child.stdin.flush.side_effect = lambda: self.assertTrue(marker.exists())
                child.stdin.close.side_effect = lambda: self.assertFalse(marker.exists())
                self.assertEqual(watch.forge.start(), "OS started")
                child.stdin.flush.assert_called_once()
                child.stdin.close.assert_called_once()

    def test_disappearance_recovers_once_then_drains(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(watch.forge,"RESTS",Path(folder)/"stop"), \
             patch.object(watch,"queue",side_effect=[self.jobs, self.jobs, {"two":"Other"}, {}]), \
             patch.object(watch,"observe",side_effect=[dict(writer=x) for x in (True,False,True,True)]), \
             patch.object(watch,"record") as record, patch.object(watch.time,"sleep"), \
             patch.object(watch,"recover",return_value="OS started") as start:
            watch.follow(None,self.jobs,watch.time.time()+90)
        start.assert_called_once()
        self.assertEqual(record.call_args.args[0]["action"],"drained")

    def test_scope_rechecked_under_transition_and_database_locks(self):
        service = Mock()
        service.store.side_effect = lambda operation: operation(None)
        with tempfile.TemporaryDirectory() as folder, patch.multiple(watch.forge,
                PLACE=Path(folder), HOME=Path(folder), RESTS=Path(folder)/"stop"), \
                patch.object(watch.forge,"runs",return_value=False), \
                patch.object(watch.forge,"launch_service") as launch, \
                patch.object(watch,"scope",side_effect=[{"new":"Added during restart"},self.jobs]):
            deadline = watch.time.time()+60
            self.assertEqual(watch.recover(service,self.jobs,deadline),"changed")
            launch.assert_not_called()
            watch.recover(service,self.jobs,deadline)
            launch.assert_called_once_with()
            watch.forge.RESTS.touch()
            self.assertIsNone(watch.recover(service,self.jobs,deadline))
            launch.assert_called_once_with()

    def test_stop_with_lost_pid_receipt(self):
        with tempfile.TemporaryDirectory() as folder, patch.multiple(watch.forge,
                PLACE=Path(folder), RESTS=Path(folder)/"stop"), \
                patch.object(watch.forge,"runs",side_effect=[True,False]), \
                patch.object(watch.forge,"role_owner",return_value=123), \
                patch.object(watch.forge.os,"pidfd_open",return_value=456), \
                patch.object(watch.forge.os,"close"), \
                patch.object(Path,"read_bytes",return_value=bytes(watch.forge.APP/"bin/knowledge_service.py")), \
                patch.object(watch.forge.signal,"pidfd_send_signal") as send, \
                patch.object(watch.forge,"stop_report",return_value="ok"):
            self.assertEqual(watch.forge.stop(),"ok")
            send.assert_called_once_with(456,watch.forge.signal.SIGTERM)
            self.assertTrue(watch.forge.RESTS.exists())


if __name__ == "__main__":
    unittest.main()
