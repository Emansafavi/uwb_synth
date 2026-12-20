// Direct checks cover malformed packets and clock gaps that JSON paths cannot express.
try {
    var patch = (thisProcess.nowExecutingPath.dirname.dirname +/+ "dance_contact.scd").load;
    var check = { |distances, expected, gapAt|
        var step = patch[\tracker].value, fires = List.new;
        distances.do { |d,i|
            var now = (i / 20) + if(i >= (gapAt ? inf), 0.21, 0);
            if(step.(d, now)[1]) { fires.add(i) };
        };
        if(fires.asArray != expected) { Error("Unexpected gong sequence " ++ fires).throw }
    };
    check.([0.70,0.70,0.70,0.701,0.69,0.71,0.69,0.72,0.71], [8]);
    check.([0.5,0.5,0.9,0.9], []);
    check.([0.5,0.5,0.5,0.9,0.9], [], 3);
    [-1, nil, "bad", inf].do { |bad| check.([0,0,0,bad,0.9,0.9], []) };
    check.([0.5,0.5,0.5,0.9,1,1,0,0,0,0.8,0.9], [4,10]);
    "8 direct tracker checks passed".postln;
    0.exit;
} { |err| err.reportError; 1.exit };
