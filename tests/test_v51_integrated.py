from systems.v51_integrated import V51DeviceState, Tether

def test_seeded_override_repeatable():
    a,b=V51DeviceState(3),V51DeviceState(3)
    a.override_probability=b.override_probability=1
    assert a.turn_start()['override'] == b.turn_start()['override']

def test_override_restores_and_history_bounded():
    s=V51DeviceState(1); s.override_probability=1
    for _ in range(30): s.turn_start()
    assert len(s.override_history) <= 8
    assert s.override_cooldown >= 0

def test_feather_shedding_reduces_stage():
    s=V51DeviceState(); s.feather_stage=4
    assert s.shed_feathers(True)
    assert s.feather_stage == 2

def test_tether_tension_distance():
    t=Tether(0,0,3)
    assert t.update(2,0)==0
    assert t.update(5,0)==20

def test_lattice_and_calibration_progress():
    s=V51DeviceState()
    assert not s.lattice_step(True)
    assert s.lattice_step(True) is False
    assert s.lattice_step(True) is True
    assert s.calibrate(1,2,2)
    assert s.calibration[1] == 1

def test_equilibrium_balance_changes_with_weight():
    s=V51DeviceState()
    assert s.balance(2,3)==6
    assert s.balance(2,4)==8
