package main

// The last digit of exp, log and power, the same in every engine.
//
// Go's own Exp and Pow may be wrong in the last digit, and Python's are
// wrong in different places. Kosika rounds these answers to nine places,
// which hides that, except when the answer is large or falls almost exactly
// between two roundings. Only then is the answer worked out again with many
// more digits. kosika/exact.py does the same.

import (
	"math"
	"math/big"
)

const (
	// doubt is a little more than either engine's library can be wrong by.
	doubt       = 1.0 / (1 << 50)
	carefulBits = 320
)

func careful() *big.Float { return new(big.Float).SetPrec(carefulBits) }

func settledFloat(quick float64, again func() *big.Float) float64 {
	if quick == 0 || math.IsInf(quick, 0) || math.IsNaN(quick) {
		return quick
	}
	if roundTo9(quick*(1-doubt)) == roundTo9(quick*(1+doubt)) {
		return quick
	}
	out, _ := again().Float64()
	return out
}

// carefulExp halves x until its series is short, then squares back up.
func carefulExp(x *big.Float) *big.Float {
	small, halvings := careful().Set(x), 0
	for small.Sign() != 0 && small.MantExp(nil) > -16 {
		small.Quo(small, big.NewFloat(2))
		halvings++
	}
	total, term := careful().SetInt64(1), careful().SetInt64(1)
	for n := int64(1); n <= 24; n++ {
		term.Mul(term, small)
		term.Quo(term, careful().SetInt64(n))
		total.Add(total, term)
	}
	for ; halvings > 0; halvings-- {
		total.Mul(total, total)
	}
	return total
}

// carefulLog improves the quick answer; each step triples its digits.
func carefulLog(x float64) *big.Float {
	target, y := careful().SetFloat64(x), careful().SetFloat64(math.Log(x))
	for step := 0; step < 3; step++ {
		e := carefulExp(y)
		change := careful().Sub(target, e)
		change.Quo(change, careful().Add(target, e))
		y.Add(y, change.Mul(change, big.NewFloat(2)))
	}
	return y
}

func exactExp(x float64) float64 {
	return settledFloat(math.Exp(x), func() *big.Float { return carefulExp(careful().SetFloat64(x)) })
}

func exactLog(x float64) float64 {
	return settledFloat(math.Log(x), func() *big.Float { return carefulLog(x) })
}

func exactPower(base, exponent float64) float64 {
	return settledFloat(math.Pow(base, exponent), func() *big.Float {
		if exponent != math.Trunc(exponent) || math.Abs(exponent) > maxPower {
			product := careful().Mul(carefulLog(base), careful().SetFloat64(exponent))
			return carefulExp(product)
		}
		out, square := careful().SetInt64(1), careful().SetFloat64(base)
		for n := int(math.Abs(exponent)); n > 0; n >>= 1 {
			if n&1 == 1 {
				out.Mul(out, square)
			}
			square.Mul(square, square)
		}
		if exponent < 0 {
			out.Quo(careful().SetInt64(1), out)
		}
		return out
	})
}
